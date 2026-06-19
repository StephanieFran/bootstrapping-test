"""
bootstrap.py
------------
Bootstrapping da curva zero-cupom a partir de títulos públicos brasileiros.

Responsabilidade única deste módulo: receber títulos já parseados e o
calendário de feriados, e devolver a curva zero-cupom completa — um
vértice (du, prazo_anos, fator_desconto, taxa_spot) por data de pagamento.

Fundamentação matemática (resumo — detalhes no enunciado):

    1. Cada título j tem preço PU_j = Σ_i  C_ji · d_i
        onde C_ji é o fluxo na data i e d_i o fator de desconto incógnito.

    2. Com m títulos e n datas distintas de pagamento, isso forma o sistema:
        C · d = P    (C ∈ R^{m×n}, d ∈ R^n, P ∈ R^m)

    3. Se os títulos forem ordenados por vencimento e cada um introduzir
        uma nova data de pagamento, C é quadrada e triangular
        inferior — e o sistema é resolvido por substituição progressiva
        (forward substitution) em O(n²), sem inversão de matriz.

    4. Recuperação da taxa spot:  s_i = d_i^(-1/p_i) - 1
        onde p_i = DU_i / 252 é o prazo em anos do i-ésimo vértice.

    5. Convenção de DU para vértices: quando a data de vencimento contratual
        cai em feriado ou fim de semana, o pagamento efetivo ocorre no
        próximo dia útil subsequente — e é essa data ajustada que define
        o prazo de precificação (DU). Assim, 2027-01-01 (feriado,
        sexta-feira) tem DU=148 porque o próximo dia útil é 2027-01-04
        (segunda-feira), que conta 148 dias úteis a partir de 2026-06-01.
        Isso é matematicamente consistente com fator_desconto=0.925696
        e taxa_spot=0.140498 do enunciado.
"""

from dataclasses import dataclass
from datetime import date
from typing import List, Dict

from calendar_utils import (
    count_business_days,
    next_business_day,
    business_days_to_years,
    DAYS_IN_YEAR,
)
from parser import Titulo


# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

REPRECIFICACAO_TOLERANCIA: float = 1e-4
"""
Tolerância máxima para o erro de re-precificação (R5 do enunciado).
|PU_calculado - PU_mercado| < 1e-4 para cada título.
"""


# ---------------------------------------------------------------------------
# Estrutura de saída: vértice da curva
# ---------------------------------------------------------------------------

@dataclass
class Vertice:
    """
    Um ponto (vértice) da curva zero-cupom.

    Agrupa todas as grandezas associadas a uma data de pagamento:
    o prazo em dias úteis e em anos, o fator de desconto e a taxa spot.

    Por que uma dataclass separada de Titulo?
    - Titulo representa a entrada (dado de mercado com fluxos e PU).
    - Vertice representa a saída (resultado computado da curva).
    - Separar os dois evita misturar responsabilidades e facilita
        serializar apenas a curva sem expor os detalhes dos títulos.
    """
    data:            date
    du:              int
    prazo_anos:      float
    fator_desconto:  float
    taxa_spot:       float

    def __repr__(self) -> str:
        return (
            f"Vertice(data={self.data.isoformat()}, du={self.du}, "
            f"prazo={self.prazo_anos:.4f}, fd={self.fator_desconto:.6f}, "
            f"spot={self.taxa_spot:.6f})"
        )


@dataclass
class ResultadoBootstrap:
    """
    Resultado completo do bootstrapping: curva + metadados de validação.

    Campos
    ------
    data_base : date
        Data de referência do pregão usado como entrada.
    curva : list[Vertice]
        Vértices da curva zero-cupom, ordenados por data ascendente.
    erro_reprecificacao : float
        Erro máximo de re-precificação entre todos os títulos de entrada.
        Deve ser < REPRECIFICACAO_TOLERANCIA (1e-4).
    """
    data_base:            date
    curva:                List[Vertice]
    erro_reprecificacao:  float


# ---------------------------------------------------------------------------
# Etapa 1 — Identificar os vértices (datas de pagamento únicas)
# ---------------------------------------------------------------------------

def _extrair_vertices(titulos: List[Titulo]) -> List[date]:
    """
    Coleta todas as datas de pagamento distintas de todos os títulos e
    retorna-as em ordem cronológica crescente.

    Essas datas são as colunas da matriz C — um vértice por coluna.

    Por que usar set para coletar?
    A NTN-F e a LTN de mesmo vencimento podem compartilhar datas de
    cupom. O set elimina duplicatas automaticamente em O(1) por inserção.

    Parâmetros
    ----------
    titulos : list[Titulo]
        Títulos parseados pelo parser.py, em qualquer ordem.

    Retorna
    -------
    list[date]
        Datas únicas de pagamento, ordenadas ascendentemente.
    """
    datas: set = set()
    for titulo in titulos:
        datas.update(titulo.fluxos.keys())
    return sorted(datas)


# ---------------------------------------------------------------------------
# Etapa 2 — Montar a matriz C e o vetor P
# ---------------------------------------------------------------------------

def _montar_sistema(
    titulos: List[Titulo],
    vertices: List[date],
) -> tuple:
    """
    Constrói a matriz de fluxos C (m × n) e o vetor de preços P (m,).

    C[j][i] = valor futuro pago pelo título j na data vertices[i].
                Zero se o título j não paga nada nessa data.
    P[j]    = PU de mercado do título j.

    Implementação com listas Python puras (sem numpy):
    - Para n=3 (exemplo do desafio), listas são idênticas em performance.
    - Evita dependência de numpy apenas para alocar uma matriz pequena.
    - A estrutura é transparente e auditável linha a linha.

    Por que dict para o índice de vértice?
    Buscar o índice de uma data em uma lista seria O(n) por título por
    fluxo. Com um dict {date: int}, a busca é O(1).

    Parâmetros
    ----------
    titulos : list[Titulo]
        Títulos ordenados por vencimento (como retornados pelo parser).
    vertices : list[date]
        Datas de pagamento únicas, ordenadas (como retornadas por
        _extrair_vertices).

    Retorna
    -------
    tuple[list[list[float]], list[float]]
        (C, P) onde C é lista de listas e P é lista de floats.
    """
    n = len(vertices)
    m = len(titulos)

    # Índice inverso: data → posição na coluna
    indice_vertice: Dict[date, int] = {d: i for i, d in enumerate(vertices)}

    # Inicializar C com zeros (m linhas × n colunas)
    C = [[0.0] * n for _ in range(m)]
    P = [0.0] * m

    for j, titulo in enumerate(titulos):
        P[j] = titulo.pu_mercado
        for data, valor in titulo.fluxos.items():
            i = indice_vertice[data]
            C[j][i] = valor

    return C, P


# ---------------------------------------------------------------------------
# Etapa 3 — Resolver C·d = P por substituição progressiva
# ---------------------------------------------------------------------------

def _forward_substitution(C: list, P: list) -> list:
    """
    Resolve o sistema triangular inferior C·d = P por substituição
    progressiva (forward substitution).

    Algoritmo:
        Para j = 0, 1, ..., n-1:
        d[j] = (P[j] - Σ_{i=0}^{j-1} C[j][i] · d[i]) / C[j][j]

    Complexidade: O(n²) — ótima para sistemas triangulares.

    Por que não usar numpy.linalg.solve?
    - O sistema é triangular inferior: a estrutura especial torna a
        substituição progressiva exata e mais rápida que o solver geral.
    - numpy.linalg.solve usa LU decomposition internamente — O(n³) —
        o que seria desperdício para uma matriz já triangularizada.

    Por que não numpy.linalg.solve_triangular?
    - solve_triangular é O(n²) como este algoritmo, mas adicionaria
        a dependência de numpy para uma função de 6 linhas.

    Parâmetros
    ----------
    C : list[list[float]]
        Matriz triangular inferior m×n (m == n para sistema quadrado).
    P : list[float]
        Vetor de preços de mercado.

    Retorna
    -------
    list[float]
        Vetor d de fatores de desconto.

    Lança
    -----
    ValueError
        Se a matriz não for quadrada ou se um elemento diagonal for zero
        (sistema singular — não há solução única).
    """
    n = len(P)
    n_colunas = len(C[0]) if C else 0
    # Sistema quadrado: número de títulos (linhas) == número de vértices (colunas)
    if len(C) != n_colunas:
        raise ValueError(
            f"Sistema não-quadrado: {len(C)} títulos × {n_colunas} vértices. "
            f"É necessário exatamente um título por vértice para que "
            f"a matriz C seja quadrada e o sistema tenha solução única."
        )

    d = [0.0] * n

    for j in range(n):
        # Verificar diagonal antes de dividir
        if abs(C[j][j]) < 1e-12:
            raise ValueError(
                f"Elemento diagonal C[{j}][{j}] ≈ 0: sistema singular. "
                f"Verifique se há títulos com fluxo nulo no vencimento."
            )

        # Acumular a contribuição dos fatores já resolvidos
        soma = sum(C[j][i] * d[i] for i in range(j))

        # Isolar d[j]
        d[j] = (P[j] - soma) / C[j][j]

    return d


# ---------------------------------------------------------------------------
# Etapa 4 — Converter fatores de desconto em taxas spot
# ---------------------------------------------------------------------------

def _fator_para_taxa_spot(fator: float, prazo_anos: float) -> float:
    """
    Converte um fator de desconto em taxa spot anual (base 252).

    Fórmula:  s = d^(-1/p) - 1

    Derivação a partir da definição do fator de desconto:
        d = 1 / (1+s)^p
        (1+s)^p = 1/d
        1+s = (1/d)^(1/p) = d^(-1/p)
        s = d^(-1/p) - 1

    Por que não usar math.log?
    A fórmula direta com potenciação é numericamente estável para os
    valores típicos de mercado (d entre 0,8 e 1,0; p entre 0,01 e 5).
    log seria necessário apenas para potências muito grandes ou muito
    pequenas, o que não ocorre em curvas de curto/médio prazo.

    Parâmetros
    ----------
    fator : float
        Fator de desconto d_i (deve ser positivo e menor que 1).
    prazo_anos : float
        Prazo em anos p_i = DU_i / 252 (deve ser positivo).

    Retorna
    -------
    float
        Taxa spot anual em decimal (ex: 0.143798 para 14,3798% a.a.).

    Lança
    -----
    ValueError
        Se fator <= 0 ou prazo_anos <= 0 (resultado matematicamente
        indefinido).
    """
    if fator <= 0:
        raise ValueError(
            f"Fator de desconto inválido: {fator}. "
            f"Deve ser positivo — fator negativo indica erro nos dados."
        )
    if prazo_anos <= 0:
        raise ValueError(
            f"Prazo inválido: {prazo_anos}. "
            f"Deve ser positivo — prazo zero ou negativo é indefinido."
        )

    return fator ** (-1.0 / prazo_anos) - 1.0


# ---------------------------------------------------------------------------
# Etapa 5 — Re-precificação (validação R5)
# ---------------------------------------------------------------------------

def _reprecificar(titulo: Titulo, curva_fd: Dict[date, float]) -> float:
    """
    Recalcula o PU de um título usando os fatores de desconto extraídos
    pela curva, e retorna o erro absoluto em relação ao PU de mercado.

    Fórmula:  PU_calc = Σ_i  Fluxo_i · d_i

    Este é o R5 do enunciado: se o bootstrapping foi feito corretamente,
    re-precificar com os próprios fatores de desconto deve reproduzir
    exatamente os preços de entrada. O erro deve ser ∼ 0 (< 1e-4).

    Por que o erro pode não ser exatamente zero?
    Erros de ponto flutuante (IEEE 754) acumulam-se em operações de
    multiplicação e soma. Para n=3, o erro é da ordem de 1e-10 — bem
    abaixo da tolerância de 1e-4. Em sistemas maiores, pode chegar a
    1e-8 mas ainda fica dentro da tolerância.

    Parâmetros
    ----------
    titulo : Titulo
        Título de entrada com fluxos e PU de mercado.
    curva_fd : dict[date, float]
        Mapeamento data → fator_de_desconto da curva gerada.

    Retorna
    -------
    float
        Erro absoluto |PU_calculado - PU_mercado|.

    Lança
    -----
    KeyError
        Se alguma data de fluxo do título não estiver na curva — indica
        inconsistência entre a curva gerada e o título de entrada.
    """
    pu_calculado = sum(
        fluxo * curva_fd[data]
        for data, fluxo in titulo.fluxos.items()
    )
    return abs(pu_calculado - titulo.pu_mercado)


# ---------------------------------------------------------------------------
# Função principal: bootstrapping completo
# ---------------------------------------------------------------------------

def bootstrapping(
    titulos: List[Titulo],
    holidays: frozenset,
    data_base: date,
) -> ResultadoBootstrap:
    """
    Executa o bootstrapping completo e retorna a curva zero-cupom.

    Fluxo de execução:
        1. Extrair vértices (datas de pagamento únicas, ordenadas).
        2. Montar a matriz C e o vetor P.
        3. Resolver C·d = P por substituição progressiva.
        4. Para cada vértice, calcular DU, prazo e taxa spot.
        5. Validar re-precificação (R5).

    Convenção de DU para vértices (importante):
        Quando a data de vencimento contratual cai em feriado ou fim de
        semana, o pagamento efetivo e a liquidação ocorrem no próximo dia
        útil subsequente — e é essa data ajustada que é usada para contar
        DU e precificar o título. Usamos next_business_day() para obter
        essa data de liquidação efetiva antes de chamar count_business_days.
        Para datas que já são dias úteis, next_business_day() retorna a
        própria data sem alteração. Para 2027-01-01 (feriado, sexta-feira),
        retorna 2027-01-04 (segunda-feira), resultando em DU=148, conforme
        o enunciado.

    Parâmetros
    ----------
    titulos : list[Titulo]
        Títulos parseados, ordenados por vencimento (como retorna o parser).
    holidays : frozenset[date]
        Feriados da ANBIMA carregados por calendar_utils.load_holidays().
    data_base : date
        Data de referência do pregão (D0).

    Retorna
    -------
    ResultadoBootstrap
        Curva zero-cupom com todos os vértices e o erro de re-precificação.

    Lança
    -----
    ValueError
        Se o sistema não puder ser resolvido (não-quadrado ou singular),
        ou se o erro de re-precificação exceder a tolerância de 1e-4.
    """
    if not titulos:
        raise ValueError("Lista de títulos está vazia.")

    # ------------------------------------------------------------------
    # 1. Extrair vértices
    # ------------------------------------------------------------------
    vertices = _extrair_vertices(titulos)

    # ------------------------------------------------------------------
    # 2. Montar sistema C · d = P
    # ------------------------------------------------------------------
    C, P = _montar_sistema(titulos, vertices)

    # ------------------------------------------------------------------
    # 3. Resolver por substituição progressiva → fatores de desconto
    # ------------------------------------------------------------------
    fatores = _forward_substitution(C, P)

    # ------------------------------------------------------------------
    # 4. Calcular DU, prazo_anos e taxa_spot para cada vértice
    # ------------------------------------------------------------------
    curva: List[Vertice] = []
    curva_fd: Dict[date, float] = {}  # para re-precificação

    for data_vertice, fator in zip(vertices, fatores):
        # Ajusta para o próximo dia útil quando o vencimento contratual
        # cai em feriado ou fim de semana: é nessa data de liquidação
        # efetiva que o pagamento ocorre, e portanto o prazo de
        # precificação deve ser calculado até ela.
        # Ex: 2027-01-01 (feriado, sexta-feira) → 2027-01-04 (segunda),
        # resultando em DU=148, conforme o enunciado.
        data_liquidacao = next_business_day(data_vertice, holidays)
        du = count_business_days(data_base, data_liquidacao, holidays)

        prazo_anos = business_days_to_years(du)
        taxa_spot = _fator_para_taxa_spot(fator, prazo_anos)

        vertice = Vertice(
            data=data_vertice,
            du=du,
            prazo_anos=round(prazo_anos, 4),
            fator_desconto=round(fator, 6),
            taxa_spot=round(taxa_spot, 6),
        )
        curva.append(vertice)
        curva_fd[data_vertice] = fator  # fator sem arredondamento p/ R5

    # ------------------------------------------------------------------
    # 5. Validação R5: re-precificação
    # ------------------------------------------------------------------
    erro_maximo = 0.0
    for titulo in titulos:
        erro = _reprecificar(titulo, curva_fd)
        if erro_maximo < erro:
            erro_maximo = erro

    if erro_maximo >= REPRECIFICACAO_TOLERANCIA:
        raise ValueError(
            f"Falha na validação R5: erro de re-precificação {erro_maximo:.2e} "
            f"excede a tolerância de {REPRECIFICACAO_TOLERANCIA:.0e}. "
            f"Verifique os dados de entrada e a estrutura da matriz C."
        )

    return ResultadoBootstrap(
        data_base=data_base,
        curva=curva,
        erro_reprecificacao=round(erro_maximo, 10),
    )
