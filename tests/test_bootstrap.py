"""
test_bootstrap.py
-----------------
Testes unitários e de integração para bootstrap.py.

Organização em seis grupos:
    1. TestExtrairVertices       → _extrair_vertices()
    2. TestMontarSistema         → _montar_sistema()
    3. TestForwardSubstitution   → _forward_substitution()
    4. TestFatorParaTaxaSpot     → _fator_para_taxa_spot()
    5. TestReprecificar          → _reprecificar()  (R5 unitário)
    6. TestBootstrapping         → bootstrapping()  (integração completa)

O grupo 6 é o mais crítico: verifica os valores exatos do enunciado
e o R5 obrigatório (erro de re-precificação < 1e-4).
"""

import pytest
import os
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from bootstrap import (
    bootstrapping,
    _extrair_vertices,
    _montar_sistema,
    _forward_substitution,
    _fator_para_taxa_spot,
    _reprecificar,
    Vertice,
    ResultadoBootstrap,
    REPRECIFICACAO_TOLERANCIA,
)
from parser import Titulo, NTNF_CUPOM_SEMESTRAL, NTNF_PRINCIPAL
from calendar_utils import load_holidays

# ---------------------------------------------------------------------------
# Fixtures: dados do exemplo do enunciado
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def holidays():
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return load_holidays(os.path.join(project_root, "feriados_nacionais_AMBIMA.xls"))


@pytest.fixture(scope="module")
def data_base():
    return date(2026, 6, 1)


@pytest.fixture(scope="module")
def ltn_jul():
    """LTN com vencimento 2026-07-01, conforme enunciado."""
    return Titulo(
        tipo="LTN",
        data_base=date(2026, 6, 1),
        vencimento=date(2026, 7, 1),
        pu_mercado=988.866252,
        taxa_indicativa=0.143798,
        fluxos={date(2026, 7, 1): 1000.0},
    )


@pytest.fixture(scope="module")
def ltn_out():
    """LTN com vencimento 2026-10-01, conforme enunciado."""
    return Titulo(
        tipo="LTN",
        data_base=date(2026, 6, 1),
        vencimento=date(2026, 10, 1),
        pu_mercado=956.259296,
        taxa_indicativa=0.140034,
        fluxos={date(2026, 10, 1): 1000.0},
    )


@pytest.fixture(scope="module")
def ntnf_jan():
    """NTN-F com vencimento 2027-01-01, conforme enunciado."""
    cupom = NTNF_CUPOM_SEMESTRAL
    return Titulo(
        tipo="NTN-F",
        data_base=date(2026, 6, 1),
        vencimento=date(2027, 1, 1),
        pu_mercado=1019.143414,
        taxa_indicativa=0.140521,
        fluxos={
            date(2026, 7, 1): cupom,
            date(2027, 1, 1): cupom + NTNF_PRINCIPAL,
        },
    )


@pytest.fixture(scope="module")
def titulos(ltn_jul, ltn_out, ntnf_jan):
    """Os três títulos do enunciado, ordenados por vencimento."""
    return [ltn_jul, ltn_out, ntnf_jan]


@pytest.fixture(scope="module")
def resultado(titulos, holidays, data_base):
    """Resultado do bootstrapping completo — reutilizado em vários testes."""
    return bootstrapping(titulos, holidays, data_base)


# ===========================================================================
# Grupo 1 — _extrair_vertices()
# ===========================================================================

class TestExtrairVertices:

    def test_tres_vertices_distintos(self, titulos):
        """
        Os três títulos geram 3 datas únicas de pagamento:
        2026-07-01, 2026-10-01, 2027-01-01.
        (A LTN jul e a NTN-F compartilham 2026-07-01 — deve aparecer uma vez.)
        """
        vertices = _extrair_vertices(titulos)
        assert len(vertices) == 3

    def test_vertices_ordenados(self, titulos):
        """Vértices devem estar em ordem cronológica ascendente."""
        vertices = _extrair_vertices(titulos)
        assert vertices == sorted(vertices)

    def test_datas_corretas(self, titulos):
        vertices = _extrair_vertices(titulos)
        assert vertices[0] == date(2026, 7, 1)
        assert vertices[1] == date(2026, 10, 1)
        assert vertices[2] == date(2027, 1, 1)

    def test_sem_duplicatas(self, ltn_jul, ntnf_jan):
        """
        LTN jul paga em 2026-07-01. NTN-F também paga cupom em 2026-07-01.
        A data deve aparecer exatamente uma vez nos vértices.
        """
        vertices = _extrair_vertices([ltn_jul, ntnf_jan])
        assert vertices.count(date(2026, 7, 1)) == 1


# ===========================================================================
# Grupo 2 — _montar_sistema()
# ===========================================================================

class TestMontarSistema:

    def test_dimensoes_corretas(self, titulos):
        """C deve ser 3×3 e P deve ter 3 elementos."""
        vertices = _extrair_vertices(titulos)
        C, P = _montar_sistema(titulos, vertices)
        assert len(C) == 3
        assert all(len(linha) == 3 for linha in C)
        assert len(P) == 3

    def test_matriz_triangular_inferior(self, titulos):
        """
        Com títulos ordenados por vencimento, C deve ser triangular
        inferior — todos os elementos acima da diagonal são zero.
        Isso é o coração da eficiência do bootstrapping.
        """
        vertices = _extrair_vertices(titulos)
        C, _ = _montar_sistema(titulos, vertices)
        n = len(vertices)
        for j in range(n):
            for i in range(j + 1, n):
                assert C[j][i] == 0.0, (
                    f"C[{j}][{i}] = {C[j][i]} ≠ 0: "
                    f"matriz não é triangular inferior."
                )

    def test_diagonal_nao_nula(self, titulos):
        """
        Elementos da diagonal devem ser não-nulos — cada título deve
        ter fluxo no seu próprio vencimento.
        """
        vertices = _extrair_vertices(titulos)
        C, _ = _montar_sistema(titulos, vertices)
        for j in range(len(vertices)):
            assert C[j][j] != 0.0, f"Diagonal C[{j}][{j}] é zero."

    def test_valores_ltn_jul(self, titulos):
        """LTN jul: paga 1000 em T1, zero em T2 e T3."""
        vertices = _extrair_vertices(titulos)
        C, P = _montar_sistema(titulos, vertices)
        assert abs(C[0][0] - 1000.0) < 1e-8
        assert C[0][1] == 0.0
        assert C[0][2] == 0.0
        assert abs(P[0] - 988.866252) < 1e-6

    def test_valores_ntnf(self, titulos):
        """
        NTN-F: paga cupom (~48.8088) em T1, zero em T2,
        cupom+principal (~1048.8088) em T3.
        """
        vertices = _extrair_vertices(titulos)
        C, P = _montar_sistema(titulos, vertices)
        assert abs(C[2][0] - NTNF_CUPOM_SEMESTRAL) < 1e-4
        assert C[2][1] == 0.0
        assert abs(C[2][2] - (NTNF_CUPOM_SEMESTRAL + NTNF_PRINCIPAL)) < 1e-4
        assert abs(P[2] - 1019.143414) < 1e-6


# ===========================================================================
# Grupo 3 — _forward_substitution()
# ===========================================================================

class TestForwardSubstitution:

    def test_sistema_identidade(self):
        """
        Se C = I (identidade) e P = [a, b, c],
        a solução é trivialmente d = [a, b, c].
        """
        C = [[1.0, 0.0, 0.0],
             [0.0, 1.0, 0.0],
             [0.0, 0.0, 1.0]]
        P = [988.866252, 956.259296, 1019.143414]
        d = _forward_substitution(C, P)
        for i in range(3):
            assert abs(d[i] - P[i]) < 1e-10

    def test_sistema_do_enunciado(self):
        """
        Valores exatos do exemplo do enunciado.
        A substituição progressiva deve reproduzir:
            d1 = 0.988866, d2 = 0.956259, d3 = 0.925696
        """
        C = [
            [1000.0,           0.0,       0.0],
            [   0.0,        1000.0,       0.0],
            [NTNF_CUPOM_SEMESTRAL, 0.0, NTNF_CUPOM_SEMESTRAL + NTNF_PRINCIPAL],
        ]
        P = [988.866252, 956.259296, 1019.143414]
        d = _forward_substitution(C, P)
        assert abs(d[0] - 0.988866) < 1e-5
        assert abs(d[1] - 0.956259) < 1e-5
        assert abs(d[2] - 0.925696) < 1e-5

    def test_sistema_1x1(self):
        """Caso degenerado: sistema 1×1 resolve diretamente."""
        d = _forward_substitution([[500.0]], [250.0])
        assert abs(d[0] - 0.5) < 1e-10

    def test_sistema_nao_quadrado_lanca_erro(self):
        """Mais títulos do que vértices → ValueError."""
        C = [[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]
        P = [1.0, 2.0, 3.0]
        with pytest.raises(ValueError, match="não-quadrado"):
            _forward_substitution(C, P)

    def test_diagonal_zero_lanca_erro(self):
        """
        Elemento diagonal nulo → sistema singular → sem solução única.
        Deve lançar ValueError com mensagem identificando a posição.
        """
        C = [[0.0, 0.0], [1.0, 1.0]]
        P = [1.0, 2.0]
        with pytest.raises(ValueError, match="singular"):
            _forward_substitution(C, P)

    def test_verifica_resultado_por_multiplicacao(self):
        """
        Verificação algébrica: C · d_calculado deve ser igual a P.
        Isso independe dos valores — vale para qualquer sistema triangular.
        """
        C = [
            [2.0, 0.0, 0.0],
            [1.0, 3.0, 0.0],
            [4.0, 2.0, 5.0],
        ]
        P = [6.0, 11.0, 28.0]
        d = _forward_substitution(C, P)
        for j in range(3):
            pu_calc = sum(C[j][i] * d[i] for i in range(3))
            assert abs(pu_calc - P[j]) < 1e-10


# ===========================================================================
# Grupo 4 — _fator_para_taxa_spot()
# ===========================================================================

class TestFatorParaTaxaSpot:

    def test_caso_enunciado_vertice_1(self):
        """d=0.988866, p=21/252 → s ≈ 0.143798"""
        s = _fator_para_taxa_spot(0.988866252, 21 / 252)
        assert abs(s - 0.143798) < 1e-5

    def test_caso_enunciado_vertice_2(self):
        """d=0.956259, p=86/252 → s ≈ 0.140034"""
        s = _fator_para_taxa_spot(0.956259296, 86 / 252)
        assert abs(s - 0.140034) < 1e-5

    def test_caso_enunciado_vertice_3(self):
        """d=0.925696, p=148/252 → s ≈ 0.140498"""
        s = _fator_para_taxa_spot(0.925696, 148 / 252)
        assert abs(s - 0.140498) < 1e-5

    def test_fator_1_taxa_zero(self):
        """
        d=1.0 significa sem desconto → taxa = 0%.
        Corresponde a um prazo de zero anos (caso teórico).
        """
        s = _fator_para_taxa_spot(1.0, 1.0)
        assert abs(s - 0.0) < 1e-10

    def test_fator_negativo_lanca_erro(self):
        with pytest.raises(ValueError, match="positivo"):
            _fator_para_taxa_spot(-0.5, 1.0)

    def test_prazo_zero_lanca_erro(self):
        with pytest.raises(ValueError, match="positivo"):
            _fator_para_taxa_spot(0.99, 0.0)

    def test_inversibilidade(self):
        """
        Ida e volta: d → s → d deve reproduzir o fator original.
        Verifica que a fórmula e sua inversa são consistentes.
        """
        d_original = 0.925696
        p = 148 / 252
        s = _fator_para_taxa_spot(d_original, p)
        d_reconstruido = 1.0 / (1.0 + s) ** p
        assert abs(d_reconstruido - d_original) < 1e-10


# ===========================================================================
# Grupo 5 — _reprecificar()
# ===========================================================================

class TestReprecificar:

    def test_erro_zero_com_fatores_exatos(self, ltn_jul):
        """
        Se usarmos o fator de desconto exato calculado a partir do PU,
        o erro de re-precificação deve ser zero (ou ponto flutuante ≈ 0).
        """
        # d = PU / 1000 para LTN
        d_exato = ltn_jul.pu_mercado / 1000.0
        curva_fd = {date(2026, 7, 1): d_exato}
        erro = _reprecificar(ltn_jul, curva_fd)
        assert erro < 1e-10

    def test_erro_detectado_com_fator_errado(self, ltn_jul):
        """
        Se o fator de desconto estiver errado (0.99 em vez de 0.988866),
        o erro deve ser detectado e ser maior que a tolerância.
        """
        curva_fd = {date(2026, 7, 1): 0.99}
        erro = _reprecificar(ltn_jul, curva_fd)
        assert erro > REPRECIFICACAO_TOLERANCIA

    def test_ntnf_dois_fluxos(self, ntnf_jan):
        """
        Re-precificação da NTN-F soma dois fluxos descontados.
        Com os fatores corretos, o erro deve ser zero.
        """
        d1 = 0.988866252  # d para 2026-07-01
        d3 = 0.925696     # d para 2027-01-01
        cupom = NTNF_CUPOM_SEMESTRAL
        pu_calc = cupom * d1 + (cupom + NTNF_PRINCIPAL) * d3
        curva_fd = {
            date(2026, 7, 1):  d1,
            date(2027, 1, 1):  d3,
        }
        erro = _reprecificar(ntnf_jan, curva_fd)
        assert erro < 1e-3  # tolerância maior pois usamos valores arredondados


# ===========================================================================
# Grupo 6 — bootstrapping() : integração completa com o enunciado
# ===========================================================================

class TestBootstrapping:

    # -----------------------------------------------------------------------
    # Estrutura do resultado
    # -----------------------------------------------------------------------

    def test_retorna_resultado_bootstrap(self, resultado):
        assert isinstance(resultado, ResultadoBootstrap)

    def test_data_base_correta(self, resultado, data_base):
        assert resultado.data_base == data_base

    def test_tres_vertices_na_curva(self, resultado):
        assert len(resultado.curva) == 3

    def test_todos_vertices_sao_Vertice(self, resultado):
        for v in resultado.curva:
            assert isinstance(v, Vertice)

    def test_curva_ordenada_por_data(self, resultado):
        datas = [v.data for v in resultado.curva]
        assert datas == sorted(datas)

    # -----------------------------------------------------------------------
    # Vértice 1: LTN 2026-07-01
    # -----------------------------------------------------------------------

    def test_vertice1_data(self, resultado):
        assert resultado.curva[0].data == date(2026, 7, 1)

    def test_vertice1_du(self, resultado):
        """DU=21 conforme enunciado."""
        assert resultado.curva[0].du == 21

    def test_vertice1_prazo_anos(self, resultado):
        """prazo_anos = 21/252 ≈ 0.0833"""
        assert abs(resultado.curva[0].prazo_anos - 0.0833) < 0.001

    def test_vertice1_fator_desconto(self, resultado):
        """fator_desconto = 0.988866 conforme enunciado."""
        assert abs(resultado.curva[0].fator_desconto - 0.988866) < 1e-5

    def test_vertice1_taxa_spot(self, resultado):
        """
        taxa_spot = 0.143798 conforme enunciado.
        Dica do enunciado: para LTN, taxa_spot deve coincidir com
        taxa_indicativa — um teste de sanidade barato.
        """
        assert abs(resultado.curva[0].taxa_spot - 0.143798) < 1e-5

    def test_vertice1_spot_igual_indicativa(self, resultado, ltn_jul):
        """
        Sanidade do enunciado: taxa_spot da LTN deve coincidir com
        sua taxa indicativa ANBIMA (pois LTN é zero-cupom).
        """
        assert abs(resultado.curva[0].taxa_spot - ltn_jul.taxa_indicativa) < 1e-4

    # -----------------------------------------------------------------------
    # Vértice 2: LTN 2026-10-01
    # -----------------------------------------------------------------------

    def test_vertice2_data(self, resultado):
        assert resultado.curva[1].data == date(2026, 10, 1)

    def test_vertice2_du(self, resultado):
        """DU=86 conforme enunciado."""
        assert resultado.curva[1].du == 86

    def test_vertice2_fator_desconto(self, resultado):
        assert abs(resultado.curva[1].fator_desconto - 0.956259) < 1e-5

    def test_vertice2_taxa_spot(self, resultado):
        assert abs(resultado.curva[1].taxa_spot - 0.140034) < 1e-5

    def test_vertice2_spot_igual_indicativa(self, resultado, ltn_out):
        """Sanidade: LTN out taxa_spot == taxa_indicativa."""
        assert abs(resultado.curva[1].taxa_spot - ltn_out.taxa_indicativa) < 1e-4

    # -----------------------------------------------------------------------
    # Vértice 3: NTN-F 2027-01-01
    # -----------------------------------------------------------------------

    def test_vertice3_data(self, resultado):
        assert resultado.curva[2].data == date(2027, 1, 1)

    def test_vertice3_du(self, resultado):
        """
        DU=148 conforme enunciado.

        2027-01-01 (Confraternização Universal) é feriado, sexta-feira.
        O pagamento efetivo ocorre no próximo dia útil: 2027-01-04
        (segunda-feira). count_business_days(2026-06-01, 2027-01-04) == 148.
        O bootstrapping obtém esse resultado via next_business_day(), que é
        a convenção correta do mercado para datas de liquidação.
        """
        assert resultado.curva[2].du == 148

    def test_vertice3_fator_desconto(self, resultado):
        assert abs(resultado.curva[2].fator_desconto - 0.925696) < 1e-5

    def test_vertice3_taxa_spot(self, resultado):
        assert abs(resultado.curva[2].taxa_spot - 0.140498) < 1e-5

    def test_vertice3_spot_diferente_indicativa(self, resultado, ntnf_jan):
        """
        Para a NTN-F, taxa_spot ≠ taxa_indicativa.
        A taxa indicativa (0.140521) é a TIR do título com cupons —
        ela mistura os prazos de todos os fluxos. A taxa_spot (0.140498)
        é a taxa "pura" do vértice 2027-01-04 (data de liquidação efetiva
        de 2027-01-01), sem contaminação dos cupons intermediários.
        A pequena diferença é esperada e revela o que o bootstrapping
        "descasca".
        """
        assert resultado.curva[2].taxa_spot != ntnf_jan.taxa_indicativa
        # Confirmar que a diferença é pequena mas não nula
        diff = abs(resultado.curva[2].taxa_spot - ntnf_jan.taxa_indicativa)
        assert 0 < diff < 0.01

    # -----------------------------------------------------------------------
    # R5 — Re-precificação (requisito obrigatório do enunciado)
    # -----------------------------------------------------------------------

    def test_r5_erro_abaixo_da_tolerancia(self, resultado):
        """
        R5 OBRIGATÓRIO: o erro de re-precificação deve ser < 1e-4.
        Este é o teste central que valida toda a cadeia:
        parse → matriz → substituição → fatores → re-precificação.
        """
        assert resultado.erro_reprecificacao < REPRECIFICACAO_TOLERANCIA

    def test_r5_erro_proximo_de_zero(self, resultado):
        """
        Para n=3 com aritmética de ponto flutuante IEEE 754, o erro
        deve ser da ordem de 1e-10 — muito abaixo de 1e-4.
        """
        assert resultado.erro_reprecificacao < 1e-6

    def test_r5_reprecificacao_manual_ltn_jul(self, resultado, ltn_jul):
        """
        Verificação manual da re-precificação da LTN de julho:
        PU = 1000 * d1 deve reproduzir 988.866252.

        Nota sobre tolerância: resultado.curva[0].fator_desconto é arredondado
        para 6 casas decimais (0.988866 em vez de 0.988866252). Multiplicado
        por 1000, isso introduz erro de ~0.000252, dentro de 1e-3 mas fora
        de 1e-4. O R5 real usa o fator sem arredondamento (curva_fd interna)
        — por isso resultado.erro_reprecificacao == 0. Este teste verifica a
        representação pública arredondada, aceitando tolerância de 5e-4.
        """
        d1 = resultado.curva[0].fator_desconto
        pu_calc = 1000.0 * d1
        assert abs(pu_calc - ltn_jul.pu_mercado) < 5e-4

    def test_r5_reprecificacao_manual_ntnf(self, resultado, ntnf_jan):
        """
        Verificação manual da NTN-F com fatores arredondados (6 casas).
        Mesmo raciocínio do teste anterior: o arredondamento público acumula
        erro em dois fluxos. O R5 oficial usa fatores de precisão completa.
        Tolerância de 5e-4 cobre o efeito do arredondamento documentado.
        """
        d1 = resultado.curva[0].fator_desconto
        d3 = resultado.curva[2].fator_desconto
        cupom = NTNF_CUPOM_SEMESTRAL
        pu_calc = cupom * d1 + (cupom + NTNF_PRINCIPAL) * d3
        assert abs(pu_calc - ntnf_jan.pu_mercado) < 5e-4

    # -----------------------------------------------------------------------
    # Comportamentos de borda e erros
    # -----------------------------------------------------------------------

    def test_lista_vazia_lanca_erro(self, holidays, data_base):
        with pytest.raises(ValueError, match="vazia"):
            bootstrapping([], holidays, data_base)

    def test_sistema_nao_quadrado_lanca_erro(self, holidays, data_base, ltn_jul):
        """
        Dois títulos que pagam na mesma data → C não-quadrada → erro.
        (Dois títulos, mas apenas um vértice.)
        """
        ltn_jul_copia = Titulo(
            tipo="LTN",
            data_base=date(2026, 6, 1),
            vencimento=date(2026, 7, 1),
            pu_mercado=987.0,
            taxa_indicativa=0.15,
            fluxos={date(2026, 7, 1): 1000.0},
        )
        with pytest.raises(ValueError, match="não-quadrado"):
            bootstrapping([ltn_jul, ltn_jul_copia], holidays, data_base)
