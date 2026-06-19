"""
calendar_utils.py
-----------------
Utilitários de calendário para o mercado financeiro brasileiro.

Responsabilidade única deste módulo: responder à pergunta
"quantos dias úteis existem entre a data A e a data B?",
seguindo as convenções da ANBIMA (base 252 dias úteis/ano).

Convenção de contagem adotada:
    - O dia inicial (data-base) NÃO é contado.
    - O dia final (vencimento) É contado, se for dia útil.
    - Isso é o padrão do mercado brasileiro de renda fixa:
    DU(2026-06-01 → 2026-07-01) = 21, conforme o enunciado.

Dependências externas:
    - xlrd: única biblioteca necessária para ler arquivos .xls legados.
    O formato .xls (Excel 97-2003) não é suportado por openpyxl,
    que só lê .xlsx. xlrd >= 2.0 lê apenas .xls por design.
"""

import xlrd
from datetime import date, timedelta

# ---------------------------------------------------------------------------
# Constante de convenção de mercado
# ---------------------------------------------------------------------------

DAYS_IN_YEAR: int = 252
"""
Base de dias úteis por ano adotada pelo mercado brasileiro (B3/ANBIMA).
Todo prazo em anos é calculado como DU / 252.
Não use 365 ou 360 — essas bases pertencem a outras convenções
(act/365 para treasuries americanos, act/360 para alguns swaps).
"""


# ---------------------------------------------------------------------------
# Carregamento do calendário de feriados
# ---------------------------------------------------------------------------

def load_holidays(filepath: str) -> frozenset:
    """
    Lê o arquivo .xls de feriados publicado pela ANBIMA e retorna
    um frozenset de objetos ``date``.

    Por que frozenset e não list ou set?
    - ``set``: O(1) para busca — fundamental, pois is_business_day()
        é chamada para cada dia no intervalo de contagem.
    - ``frozenset``: imutável após a criação, sinalizando que este
        conjunto não deve ser modificado em tempo de execução. Erros
        acidentais (holiday_set.add(...) em outro módulo) viram
        erros de tipo, não bugs silenciosos.
    - ``list``: O(n) para busca — inaceitável para uso intensivo.

    Tratamento do formato do arquivo:
    As datas estão armazenadas como seriais numéricos do Excel
    (número de dias desde 1900-01-00). A célula de tipo 3 (XL_CELL_DATE)
    indica uma data; tipos 0 (vazio) e 1 (texto) correspondem às
    linhas de rodapé com notas e fonte, que são ignoradas.

    Parâmetros
    ----------
    filepath : str
        Caminho para o arquivo .xls de feriados da ANBIMA.

    Retorna
    -------
    frozenset[date]
        Conjunto imutável com todas as datas de feriado disponíveis.

    Lança
    -----
    FileNotFoundError
        Se o arquivo não for encontrado no caminho informado.
    ValueError
        Se o arquivo não contiver a aba 'Feriados' esperada.
    """
    try:
        workbook = xlrd.open_workbook(filepath)
    except FileNotFoundError:
        raise FileNotFoundError(
            f"Arquivo de feriados não encontrado: '{filepath}'"
        )

    # Verificar se a aba esperada existe — protege contra versões futuras
    # do arquivo com estrutura diferente.
    sheet_names = workbook.sheet_names()
    if "Feriados" not in sheet_names:
        raise ValueError(
            f"Aba 'Feriados' não encontrada. Abas disponíveis: {sheet_names}"
        )

    worksheet = workbook.sheet_by_name("Feriados")

    holidays = set()

    # A linha 0 é o cabeçalho ('Data', 'Dia da Semana', 'Feriado').
    # Iteramos a partir da linha 1.
    for row_index in range(1, worksheet.nrows):
        cell_type = worksheet.cell_type(row_index, 0)

        # XL_CELL_DATE == 3: a célula contém um serial de data do Excel.
        # Ignoramos qualquer outro tipo (texto de rodapé, células vazias).
        if cell_type != xlrd.XL_CELL_DATE:
            continue

        serial_value = worksheet.cell_value(row_index, 0)

        # xldate_as_datetime converte o serial numérico para datetime,
        # respeitando o datemode da planilha (0 = base 1900, 1 = base 1904).
        # O datemode é necessário por compatibilidade com arquivos antigos
        # criados no Excel para Mac, que usavam base 1904.
        holiday_datetime = xlrd.xldate_as_datetime(serial_value, workbook.datemode)
        holidays.add(holiday_datetime.date())

    return frozenset(holidays)


# ---------------------------------------------------------------------------
# Verificação de dia útil
# ---------------------------------------------------------------------------

def is_business_day(target_date: date, holidays: frozenset) -> bool:
    """
    Retorna True se ``target_date`` for um dia útil no calendário brasileiro.

    Um dia é NÃO útil se:
        1. For sábado (weekday() == 5) ou domingo (weekday() == 6), OU
        2. Constar no conjunto de feriados nacionais da ANBIMA.

    Por que separar essa lógica em função própria?
    Facilita testes unitários diretos (is_business_day(Natal, holidays) == False)
    e mantém count_business_days() focada apenas na iteração.

    Parâmetros
    ----------
    target_date : date
        Data a verificar.
    holidays : frozenset[date]
        Conjunto de feriados carregado por load_holidays().

    Retorna
    -------
    bool
    """
    # weekday(): 0=segunda, 1=terça, ..., 5=sábado, 6=domingo
    is_weekend = target_date.weekday() >= 5
    is_holiday = target_date in holidays  # O(1) graças ao frozenset

    return not is_weekend and not is_holiday


# ---------------------------------------------------------------------------
# Contagem de dias úteis
# ---------------------------------------------------------------------------

def count_business_days(start: date, end: date, holidays: frozenset) -> int:
    """
    Conta os dias úteis no intervalo (start, end], ou seja:
        - start NÃO é contado (convenção: a contagem começa no dia seguinte).
        - end É contado se for dia útil.

    Por que essa convenção (start exclusivo, end inclusivo)?
    É o padrão do mercado brasileiro de renda fixa. O "prazo" de um título
    com vencimento em T a partir da data-base D0 é o número de dias úteis
    que o detentor ainda precisa esperar — D0 já passou, T ainda vai ocorrer.
    Formalmente: DU = #{d : d0 < d <= T, d é dia útil}.

    Exemplo verificável pelo enunciado:
        count_business_days(2026-06-01, 2026-07-01, holidays) == 21

    Alternativas consideradas e descartadas:
    - numpy.busday_count(): seria uma dependência extra só para esta função.
        Para os intervalos do desafio (no máximo ~200 dias), a diferença de
        performance é imperceptível.
    - Fórmula fechada (5/7 * dias_corridos - feriados): imprecisa para
        intervalos curtos por causa da distribuição de fins de semana.

    Parâmetros
    ----------
    start : date
        Data inicial (exclusive) — normalmente a data-base D0.
    end : date
        Data final (inclusive) — normalmente o vencimento do título.
    holidays : frozenset[date]
        Conjunto de feriados carregado por load_holidays().

    Retorna
    -------
    int
        Número de dias úteis no intervalo (start, end].

    Lança
    -----
    ValueError
        Se end for anterior a start.
    """
    if end < start:
        raise ValueError(
            f"Data final ({end}) não pode ser anterior à data inicial ({start})."
        )

    count = 0
    current = start + timedelta(days=1)  # começa no dia APÓS start

    while current <= end:
        if is_business_day(current, holidays):
            count += 1
        current += timedelta(days=1)

    return count


# ---------------------------------------------------------------------------
# Próximo dia útil (ajuste de datas de vencimento)
# ---------------------------------------------------------------------------

def next_business_day(target_date: date, holidays: frozenset) -> date:
    """
    Retorna ``target_date`` se já for dia útil; caso contrário, retorna
    o primeiro dia útil subsequente.

    Esta função implementa a convenção obrigatória do mercado brasileiro:
    quando o vencimento contratual de um título cai em feriado ou fim de
    semana, o pagamento efetivo (e a liquidação financeira) ocorre no
    próximo dia útil. O prazo de precificação (DU) deve ser calculado até
    essa data de liquidação efetiva, não até a data contratual.

    Exemplos:
        next_business_day(date(2027, 1, 1), holidays)
            → date(2027, 1, 4)   # sexta feriado → segunda-feira
        next_business_day(date(2026, 7, 1), holidays)
            → date(2026, 7, 1)   # quarta-feira útil → sem alteração

    Parâmetros
    ----------
    target_date : date
        Data a verificar (normalmente o vencimento contratual do título).
    holidays : frozenset[date]
        Conjunto de feriados carregado por load_holidays().

    Retorna
    -------
    date
        A própria ``target_date`` se for dia útil, ou o primeiro dia útil
        posterior caso seja feriado ou fim de semana.
    """
    current = target_date
    while not is_business_day(current, holidays):
        current += timedelta(days=1)
    return current




def business_days_to_years(business_days: int) -> float:
    """
    Converte dias úteis em prazo expresso em anos, usando a base 252.

    Fórmula: p = DU / 252

    Esta é a convenção do mercado brasileiro (DCO/252 — dias corridos
    over 252). O fator de desconto e a taxa spot dependem diretamente
    deste prazo, portanto qualquer erro aqui se propaga para toda a curva.

    Parâmetros
    ----------
    business_days : int
        Número de dias úteis.

    Retorna
    -------
    float
        Prazo em anos com precisão de ponto flutuante.

    Exemplos
    --------
    >>> business_days_to_years(21)
    0.08333333333333333   # ~0.0833 conforme saída esperada do enunciado
    >>> business_days_to_years(252)
    1.0
    """
    if business_days < 0:
        raise ValueError(
            f"Dias úteis não pode ser negativo: {business_days}"
        )

    return business_days / DAYS_IN_YEAR
