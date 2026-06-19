"""
parser.py
---------
Leitura e estruturação do arquivo TXT de títulos públicos da ANBIMA.

Responsabilidade única deste módulo: transformar o arquivo TXT bruto
em estruturas de dados limpas e validadas que o bootstrap.py pode
consumir sem se preocupar com formato, encoding ou tipos.

Formato do arquivo (delimitado por @, 15 campos por linha de título):
    [0]  Titulo          → "LTN" | "NTN-F"
    [1]  Data Referencia → "20260601"  (data-base do pregão)
    [2]  Codigo SELIC    → "100000"    (ignorado)
    [3]  Data Base/Emissao → "20230106" (ignorado)
    [4]  Data Vencimento → "20260701"
    [5]  Tx. Compra      → "14,3883"   (vírgula decimal, ignorado)
    [6]  Tx. Venda       → "14,3711"   (ignorado)
    [7]  Tx. Indicativas → "14,3798"   (taxa de referência — usada como sanidade)
    [8]  PU              → "988,866252" (vírgula decimal — campo principal)
    [9..14] demais campos → ignorados

Geração de cupons da NTN-F:
    O TXT NÃO lista as datas de cupom explicitamente. A regra é:
    cupons ocorrem a cada 6 meses retroativos à data de vencimento,
    para todas as datas após a data-base.
    Ex: vencimento 2027-01-01 → cupons em 2026-07-01 e 2027-01-01.

Dependências externas:
    - dateutil.relativedelta: adição confiável de meses (evita armadilhas
    de meses com número diferente de dias ao subtrair 6 meses de datas
    como 31/07 → 31/01 que não existe).
"""

from dataclasses import dataclass, field
from datetime import date
from dateutil.relativedelta import relativedelta
from typing import Dict


# ---------------------------------------------------------------------------
# Constantes do formato e do produto financeiro
# ---------------------------------------------------------------------------

SEPARATOR: str = "@"
"""Delimitador de campos do arquivo TXT da ANBIMA."""

# Índices dos campos relevantes na linha de dados (0-based)
IDX_TIPO:        int = 0
IDX_DATA_BASE:   int = 1
IDX_VENCIMENTO:  int = 4
IDX_TX_IND:      int = 7
IDX_PU:          int = 8

TIPO_LTN:   str = "LTN"
TIPO_NTNF:  str = "NTN-F"
TIPOS_SUPORTADOS: frozenset = frozenset({TIPO_LTN, TIPO_NTNF})

NTNF_CUPOM_ANUAL:  float = 0.10
"""Taxa de cupom anual da NTN-F: 10% a.a. definida pelo Tesouro Nacional."""

NTNF_PRINCIPAL:    float = 1_000.0
"""Valor de face (principal) da NTN-F e da LTN ao vencimento."""

NTNF_CUPOM_SEMESTRAL: float = NTNF_PRINCIPAL * ((1 + NTNF_CUPOM_ANUAL) ** 0.5 - 1)
"""
Valor do cupom semestral da NTN-F.

Derivação: se a taxa anual é 10%, a taxa semestral equivalente é:
    (1 + 0,10)^(1/2) - 1 = 0,048809 → R$ 48,8088 por R$ 1.000 de face.

Por que não simplesmente 10%/2 = 5% semestral?
Porque 5% ao semestre composto daria (1,05)^2 = 10,25% ao ano, não 10%.
A NTN-F usa equivalência composta, não proporcional.
"""


# ---------------------------------------------------------------------------
# Estrutura de dados de saída
# ---------------------------------------------------------------------------

@dataclass
class Titulo:
    """
    Representa um título público com seus fluxos de caixa e preço de mercado.

    Por que dataclass e não dict ou namedtuple?
    - dict: sem validação de tipos, sem autocompletar, acesso por string.
    - namedtuple: imutável (não podemos adicionar fluxos depois de criar),
      sem valores padrão limpos.
    - dataclass: campos nomeados e tipados, mutável quando necessário,
      repr automático para debugging, suporte a valores padrão com field().

    Atributos
    ----------
    tipo : str
        "LTN" ou "NTN-F".
    data_base : date
        Data de referência do pregão (D0).
    vencimento : date
        Data de vencimento contratual do título.
    pu_mercado : float
        Preço unitário de mercado (PU) publicado pela ANBIMA.
    taxa_indicativa : float
        Taxa indicativa da ANBIMA em decimal (ex: 0.143798 para 14,3798%).
        Usada como sanidade no teste: para LTN, deve coincidir com taxa_spot.
    fluxos : Dict[date, float]
        Mapeamento data → valor futuro. Para LTN: {vencimento: 1000.0}.
        Para NTN-F: {cupom1: 48.8088, ..., vencimento: 1048.8088}.
        Ordenado por data (dict preserva inserção a partir do Python 3.7).
    """
    tipo:             str
    data_base:        date
    vencimento:       date
    pu_mercado:       float
    taxa_indicativa:  float
    fluxos:           Dict[date, float] = field(default_factory=dict)

    def __repr__(self) -> str:
        fluxos_str = ", ".join(
            f"{d.isoformat()}→{v:.4f}" for d, v in self.fluxos.items()
        )
        return (
            f"Titulo({self.tipo} venc={self.vencimento.isoformat()} "
            f"PU={self.pu_mercado:.6f} fluxos=[{fluxos_str}])"
        )


# ---------------------------------------------------------------------------
# Funções auxiliares de conversão
# ---------------------------------------------------------------------------

def _parse_date(date_str: str) -> date:
    """
    Converte string "YYYYMMDD" para objeto date.

    Por que não usar datetime.strptime?
    strptime é mais geral mas mais lento e verboso para um formato fixo.
    Fatiamento direto é O(1) e não depende de locale do sistema operacional
    (strptime com %d/%m/%Y pode se comportar diferente em alguns SOs).

    Parâmetros
    ----------
    date_str : str
        Data no formato "YYYYMMDD", ex: "20260601".

    Lança
    -----
    ValueError
        Se a string não tiver 8 caracteres ou representar data inválida.
    """
    date_str = date_str.strip()
    if len(date_str) != 8 or not date_str.isdigit():
        raise ValueError(
            f"Formato de data inválido: '{date_str}'. Esperado: 'YYYYMMDD'."
        )
    try:
        return date(int(date_str[:4]), int(date_str[4:6]), int(date_str[6:]))
    except ValueError as e:
        raise ValueError(f"Data inválida '{date_str}': {e}") from e


def _parse_float_br(value_str: str) -> float:
    """
    Converte string numérica no formato brasileiro (vírgula decimal) para float.

    O arquivo TXT da ANBIMA usa vírgula como separador decimal:
      "988,866252" → 988.866252
      "14,3798"    → 14.3798

    Não há separador de milhar no formato da ANBIMA, então a conversão
    é direta: substituir ',' por '.' e chamar float().

    Parâmetros
    ----------
    value_str : str
        Número no formato brasileiro, ex: "988,866252".

    Lança
    -----
    ValueError
        Se a string não puder ser convertida para float após a substituição.
    """
    value_str = value_str.strip().replace(",", ".")
    try:
        return float(value_str)
    except ValueError:
        raise ValueError(
            f"Valor numérico inválido: '{value_str}'. "
            f"Esperado número com vírgula decimal (ex: '988,866252')."
        )


# ---------------------------------------------------------------------------
# Geração de fluxos de caixa
# ---------------------------------------------------------------------------

def _gerar_fluxos_ltn(vencimento: date) -> Dict[date, float]:
    """
    Retorna o único fluxo da LTN: R$ 1.000 no vencimento.

    LTN é zero-cupom — nenhum pagamento intermediário.
    Isso simplifica o bootstrapping: a taxa spot é lida diretamente do PU.
    """
    return {vencimento: NTNF_PRINCIPAL}


def _gerar_fluxos_ntnf(vencimento: date, data_base: date) -> Dict[date, float]:
    """
    Gera o dicionário de fluxos da NTN-F para todas as datas de cupom
    após a data-base, mais o principal no vencimento.

    Algoritmo de geração das datas de cupom:
      1. Partindo do vencimento, subtrair 6 meses repetidamente.
      2. Incluir cada data que for estritamente posterior à data-base.
      3. Ordenar ascendente (datas mais próximas primeiro).

    Por que relativedelta e não timedelta(days=182)?
    relativedelta(months=6) garante exatamente 6 meses calendário,
    independente de anos bissextos e meses com número diferente de dias.
    timedelta(days=182) acumularia erros — após vários cupons, as datas
    derivariam das datas contratuais reais da NTN-F.

    Convenção de valor:
    - Cupons intermediários: NTNF_CUPOM_SEMESTRAL (R$ 48,8088)
    - Último fluxo (vencimento): NTNF_CUPOM_SEMESTRAL + NTNF_PRINCIPAL
      = R$ 1.048,8088 (cupom + devolução do principal)

    Parâmetros
    ----------
    vencimento : date
        Data de vencimento contratual.
    data_base : date
        Data-base do pregão. Apenas datas após data_base são incluídas.

    Retorna
    -------
    Dict[date, float]
        Dicionário {data: valor_futuro} ordenado por data ascendente.

    Lança
    -----
    ValueError
        Se nenhum fluxo futuro existir (vencimento <= data_base).
    """
    datas_cupom = []
    data_corrente = vencimento

    # Percorre de 6 em 6 meses para trás a partir do vencimento
    while data_corrente > data_base:
        datas_cupom.append(data_corrente)
        data_corrente = data_corrente - relativedelta(months=6)

    if not datas_cupom:
        raise ValueError(
            f"NTN-F com vencimento {vencimento} não possui fluxos futuros "
            f"após a data-base {data_base}."
        )

    datas_cupom.sort()  # ascendente: cupom mais próximo primeiro

    fluxos: Dict[date, float] = {}
    for i, data in enumerate(datas_cupom):
        e_ultimo = (i == len(datas_cupom) - 1)
        if e_ultimo:
            # Último fluxo: cupom + principal
            fluxos[data] = NTNF_CUPOM_SEMESTRAL + NTNF_PRINCIPAL
        else:
            fluxos[data] = NTNF_CUPOM_SEMESTRAL

    return fluxos


# ---------------------------------------------------------------------------
# Parser principal
# ---------------------------------------------------------------------------

def parse_anbima_txt(filepath: str) -> tuple:
    """
    Lê o arquivo TXT da ANBIMA e retorna (data_base, lista_de_titulos).

    Estrutura do arquivo esperada:
      Linha 0:  cabeçalho institucional ("ANBIMA - Associação...")
      Linha 1:  cabeçalho de colunas (nomes dos campos separados por @)
      Linhas 2+: dados dos títulos (um título por linha, 15 campos por @)

    Títulos suportados: LTN e NTN-F. Outras linhas (em branco, comentários,
    outros tipos de título) são silenciosamente ignoradas — isso é intencional:
    o arquivo real da ANBIMA contém muitos outros títulos (NTN-B, LFT, etc.)
    e queremos processar apenas os relevantes para o bootstrapping pré-fixado.

    Parâmetros
    ----------
    filepath : str
        Caminho para o arquivo TXT da ANBIMA.

    Retorna
    -------
    tuple[date, list[Titulo]]
        (data_base, titulos) onde:
        - data_base: date do pregão (lida da primeira linha de dados válida)
        - titulos: lista de Titulo ordenada por vencimento ascendente

    Lança
    -----
    FileNotFoundError
        Se o arquivo não existir.
    ValueError
        Se o arquivo não contiver nenhum título suportado, ou se campos
        obrigatórios (data, PU) estiverem malformados.
    """
    try:
        # encoding='latin-1': o TXT da ANBIMA usa Latin-1 (ISO-8859-1),
        # não UTF-8. Acentos em "Associação" e "padrao" precisam desse encoding.
        # errors='replace' evita crash em arquivos com bytes inesperados.
        with open(filepath, encoding="latin-1", errors="replace") as f:
            linhas = f.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(
            f"Arquivo TXT da ANBIMA não encontrado: '{filepath}'"
        )

    titulos: list = []
    data_base: date = None

    for numero_linha, linha in enumerate(linhas, start=1):
        linha = linha.strip()

        # Ignorar linhas vazias e cabeçalhos (não contêm '@' ou são texto)
        if not linha or SEPARATOR not in linha:
            continue

        campos = linha.split(SEPARATOR)

        # A linha de cabeçalho de colunas começa com "Titulo" (sem acento)
        if campos[0].strip() == "Titulo":
            continue

        # Verificar se é um tipo de título que tratamos
        tipo = campos[IDX_TIPO].strip()
        if tipo not in TIPOS_SUPORTADOS:
            continue  # NTN-B, LFT, etc. — ignorar silenciosamente

        # A partir daqui: linha de dado válida. Validar número de campos.
        if len(campos) < 9:
            raise ValueError(
                f"Linha {numero_linha}: esperado >= 9 campos, "
                f"encontrado {len(campos)}. Conteúdo: '{linha[:80]}'"
            )

        # --- Parsing dos campos ---
        try:
            data_base_linha = _parse_date(campos[IDX_DATA_BASE])
            vencimento      = _parse_date(campos[IDX_VENCIMENTO])
            pu_mercado      = _parse_float_br(campos[IDX_PU])
            taxa_indicativa = _parse_float_br(campos[IDX_TX_IND]) / 100.0
            # /100: arquivo armazena percentual (14,3798 = 14,3798%),
            # precisamos de decimal (0,143798) para uso em fórmulas.
        except ValueError as e:
            raise ValueError(f"Linha {numero_linha}: {e}") from e

        # data_base é consistente entre todas as linhas do mesmo arquivo
        if data_base is None:
            data_base = data_base_linha
        elif data_base != data_base_linha:
            raise ValueError(
                f"Linha {numero_linha}: data-base inconsistente. "
                f"Esperado {data_base}, encontrado {data_base_linha}. "
                f"O arquivo deve conter títulos de um único pregão."
            )

        # --- Geração dos fluxos de caixa ---
        if tipo == TIPO_LTN:
            fluxos = _gerar_fluxos_ltn(vencimento)
        else:  # TIPO_NTNF
            try:
                fluxos = _gerar_fluxos_ntnf(vencimento, data_base)
            except ValueError as e:
                raise ValueError(f"Linha {numero_linha} (NTN-F): {e}") from e

        titulos.append(Titulo(
            tipo=tipo,
            data_base=data_base,
            vencimento=vencimento,
            pu_mercado=pu_mercado,
            taxa_indicativa=taxa_indicativa,
            fluxos=fluxos,
        ))

    # --- Validações pós-leitura ---
    if not titulos:
        raise ValueError(
            f"Nenhum título LTN ou NTN-F encontrado em '{filepath}'. "
            f"Verifique se o arquivo está no formato correto da ANBIMA."
        )

    # Ordenar por vencimento: requisito para que a matriz C seja
    # triangular inferior no bootstrap (título mais curto primeiro).
    titulos.sort(key=lambda t: t.vencimento)

    return data_base, titulos
