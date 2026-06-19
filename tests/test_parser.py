"""
test_parser.py
--------------
Testes unitários para parser.py.

Organização em cinco grupos:
    1. TestParseDate         → _parse_date()        (conversão de datas)
    2. TestParseFloatBr      → _parse_float_br()    (conversão numérica)
    3. TestGerarFluxos       → _gerar_fluxos_ltn/ntnf()
    4. TestParseAnbimaTxt    → parse_anbima_txt()   (integração completa)
    5. TestInputsInvalidos   → erros e bordas

Por que testar funções privadas (_parse_date, _parse_float_br)?
Funções com prefixo _ são privadas por convenção em Python, mas não
por enforcement. Testá-las diretamente tem valor aqui porque:
    - São unidades lógicas independentes com comportamento bem definido.
    - Um erro nelas é difícil de diagnosticar apenas pelos testes de integração.
    - O custo de manutenção é baixo: se a assinatura mudar, os testes falham
    imediatamente, avisando que a interface interna mudou.
"""

import pytest
import os
from datetime import date

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from parser import (
    parse_anbima_txt,
    _parse_date,
    _parse_float_br,
    _gerar_fluxos_ltn,
    _gerar_fluxos_ntnf,
    Titulo,
    NTNF_CUPOM_SEMESTRAL,
    NTNF_PRINCIPAL,
    TIPO_LTN,
    TIPO_NTNF,
)

# ---------------------------------------------------------------------------
# Fixture: caminho do arquivo TXT de teste
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def txt_filepath():
    """
    Retorna o caminho do arquivo TXT de exemplo do desafio.
    Criado em data/ durante a implementação.
    """
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(project_root, "data", "anbima_20260601.txt")
    if not os.path.exists(path):
        pytest.skip(f"Arquivo de teste ausente: {path}")
    return path


@pytest.fixture(scope="module")
def parsed(txt_filepath):
    """Resultado do parse completo — reutilizado por todos os testes de integração."""
    return parse_anbima_txt(txt_filepath)


@pytest.fixture(scope="module")
def data_base(parsed):
    return parsed[0]


@pytest.fixture(scope="module")
def titulos(parsed):
    return parsed[1]


# ===========================================================================
# Grupo 1 — _parse_date()
# ===========================================================================

class TestParseDate:

    def test_formato_valido(self):
        assert _parse_date("20260601") == date(2026, 6, 1)

    def test_formato_valido_vencimento(self):
        assert _parse_date("20270101") == date(2027, 1, 1)

    def test_espacos_sao_removidos(self):
        """O arquivo pode ter espaços em volta do campo."""
        assert _parse_date("  20260601  ") == date(2026, 6, 1)

    def test_formato_curto_lanca_erro(self):
        with pytest.raises(ValueError, match="Formato de data inválido"):
            _parse_date("260601")

    def test_formato_com_separador_lanca_erro(self):
        with pytest.raises(ValueError, match="Formato de data inválido"):
            _parse_date("2026-06-01")

    def test_data_inexistente_lanca_erro(self):
        """31 de fevereiro não existe."""
        with pytest.raises(ValueError, match="inválida"):
            _parse_date("20260231")

    def test_string_vazia_lanca_erro(self):
        with pytest.raises(ValueError, match="Formato de data inválido"):
            _parse_date("")


# ===========================================================================
# Grupo 2 — _parse_float_br()
# ===========================================================================

class TestParseFloatBr:

    def test_pu_ltn(self):
        resultado = _parse_float_br("988,866252")
        assert abs(resultado - 988.866252) < 1e-8

    def test_pu_ntnf(self):
        resultado = _parse_float_br("1019,143414")
        assert abs(resultado - 1019.143414) < 1e-8

    def test_taxa_indicativa(self):
        resultado = _parse_float_br("14,3798")
        assert abs(resultado - 14.3798) < 1e-6

    def test_numero_sem_decimal(self):
        """Campos como Codigo SELIC são inteiros sem vírgula."""
        assert _parse_float_br("100000") == 100000.0

    def test_espacos_sao_removidos(self):
        assert abs(_parse_float_br("  14,3798  ") - 14.3798) < 1e-6

    def test_string_invalida_lanca_erro(self):
        with pytest.raises(ValueError, match="inválido"):
            _parse_float_br("quatorze,vírgula")

    def test_string_vazia_lanca_erro(self):
        with pytest.raises(ValueError, match="inválido"):
            _parse_float_br("")


# ===========================================================================
# Grupo 3 — _gerar_fluxos_ltn() e _gerar_fluxos_ntnf()
# ===========================================================================

class TestGerarFluxos:

    # --- LTN ---

    def test_ltn_tem_exatamente_um_fluxo(self):
        fluxos = _gerar_fluxos_ltn(date(2026, 7, 1))
        assert len(fluxos) == 1

    def test_ltn_fluxo_e_1000_no_vencimento(self):
        venc = date(2026, 7, 1)
        fluxos = _gerar_fluxos_ltn(venc)
        assert venc in fluxos
        assert abs(fluxos[venc] - 1000.0) < 1e-8

    # --- NTN-F ---

    def test_ntnf_dois_cupons(self):
        """
        NTN-F venc 2027-01-01, base 2026-06-01:
        deve gerar cupons em 2026-07-01 e 2027-01-01.
        """
        fluxos = _gerar_fluxos_ntnf(date(2027, 1, 1), date(2026, 6, 1))
        assert len(fluxos) == 2

    def test_ntnf_datas_corretas(self):
        fluxos = _gerar_fluxos_ntnf(date(2027, 1, 1), date(2026, 6, 1))
        assert date(2026, 7, 1) in fluxos
        assert date(2027, 1, 1) in fluxos

    def test_ntnf_cupom_intermediario(self):
        """Cupons intermediários valem NTNF_CUPOM_SEMESTRAL (~48,8088)."""
        fluxos = _gerar_fluxos_ntnf(date(2027, 1, 1), date(2026, 6, 1))
        cupom_intermediario = fluxos[date(2026, 7, 1)]
        assert abs(cupom_intermediario - NTNF_CUPOM_SEMESTRAL) < 1e-4
        assert abs(cupom_intermediario - 48.8088) < 1e-3

    def test_ntnf_ultimo_fluxo_cupom_mais_principal(self):
        """
        Último fluxo = cupom + principal = 48,8088 + 1000 = 1048,8088.
        É o fluxo na data de vencimento.
        """
        fluxos = _gerar_fluxos_ntnf(date(2027, 1, 1), date(2026, 6, 1))
        ultimo = fluxos[date(2027, 1, 1)]
        esperado = NTNF_CUPOM_SEMESTRAL + NTNF_PRINCIPAL
        assert abs(ultimo - esperado) < 1e-4
        assert abs(ultimo - 1048.8088) < 1e-3

    def test_ntnf_fluxos_ordenados_por_data(self):
        """Dict deve estar em ordem cronológica ascendente."""
        fluxos = _gerar_fluxos_ntnf(date(2027, 1, 1), date(2026, 6, 1))
        datas = list(fluxos.keys())
        assert datas == sorted(datas)

    def test_ntnf_vencimento_igual_base_lanca_erro(self):
        """Se não há fluxo futuro, deve lançar ValueError."""
        with pytest.raises(ValueError, match="fluxos futuros"):
            _gerar_fluxos_ntnf(date(2026, 6, 1), date(2026, 6, 1))

    def test_ntnf_vencimento_anterior_base_lanca_erro(self):
        with pytest.raises(ValueError, match="fluxos futuros"):
            _gerar_fluxos_ntnf(date(2026, 1, 1), date(2026, 6, 1))


# ===========================================================================
# Grupo 4 — parse_anbima_txt() : integração com o arquivo real do desafio
# ===========================================================================

class TestParseAnbimaTxt:

    def test_data_base_correta(self, data_base):
        """Data-base do pregão deve ser 2026-06-01."""
        assert data_base == date(2026, 6, 1)

    def test_retorna_tres_titulos(self, titulos):
        """O arquivo de exemplo tem 2 LTNs + 1 NTN-F = 3 títulos."""
        assert len(titulos) == 3

    def test_todos_sao_instancias_titulo(self, titulos):
        for t in titulos:
            assert isinstance(t, Titulo)

    def test_ordenados_por_vencimento(self, titulos):
        """
        O parser deve retornar títulos em ordem crescente de vencimento.
        Isso é pré-requisito para que a matriz C seja triangular inferior.
        """
        vencimentos = [t.vencimento for t in titulos]
        assert vencimentos == sorted(vencimentos)

    def test_ltn_julho_campos(self, titulos):
        """LTN com vencimento 2026-07-01: verifica todos os campos."""
        ltn = titulos[0]
        assert ltn.tipo == TIPO_LTN
        assert ltn.vencimento == date(2026, 7, 1)
        assert abs(ltn.pu_mercado - 988.866252) < 1e-6
        assert abs(ltn.taxa_indicativa - 0.143798) < 1e-6

    def test_ltn_outubro_campos(self, titulos):
        """LTN com vencimento 2026-10-01."""
        ltn = titulos[1]
        assert ltn.tipo == TIPO_LTN
        assert ltn.vencimento == date(2026, 10, 1)
        assert abs(ltn.pu_mercado - 956.259296) < 1e-6
        assert abs(ltn.taxa_indicativa - 0.140034) < 1e-6

    def test_ntnf_janeiro_campos(self, titulos):
        """NTN-F com vencimento 2027-01-01."""
        ntnf = titulos[2]
        assert ntnf.tipo == TIPO_NTNF
        assert ntnf.vencimento == date(2027, 1, 1)
        assert abs(ntnf.pu_mercado - 1019.143414) < 1e-6
        assert abs(ntnf.taxa_indicativa - 0.140521) < 1e-6

    def test_ltn_tem_um_fluxo(self, titulos):
        ltn = titulos[0]
        assert len(ltn.fluxos) == 1

    def test_ntnf_tem_dois_fluxos(self, titulos):
        ntnf = titulos[2]
        assert len(ntnf.fluxos) == 2

    def test_ntnf_fluxo_cupom_intermediario(self, titulos):
        """Cupom de julho da NTN-F deve ser ~48,8088."""
        ntnf = titulos[2]
        cupom = ntnf.fluxos[date(2026, 7, 1)]
        assert abs(cupom - 48.8088) < 1e-3

    def test_ntnf_fluxo_vencimento(self, titulos):
        """Fluxo no vencimento da NTN-F deve ser ~1048,8088."""
        ntnf = titulos[2]
        ultimo = ntnf.fluxos[date(2027, 1, 1)]
        assert abs(ultimo - 1048.8088) < 1e-3

    def test_taxa_indicativa_em_decimal(self, titulos):
        """
        Taxa deve estar em decimal, não em percentual.
        14,3798% → 0.143798, não 14.3798.
        """
        for t in titulos:
            assert t.taxa_indicativa < 1.0, (
                f"Taxa indicativa {t.taxa_indicativa} parece estar em "
                f"percentual em vez de decimal."
            )


# ===========================================================================
# Grupo 5 — Inputs inválidos e bordas
# ===========================================================================

class TestInputsInvalidos:

    def test_arquivo_nao_encontrado(self):
        with pytest.raises(FileNotFoundError, match="não encontrado"):
            parse_anbima_txt("/caminho/inexistente/arquivo.txt")

    def test_arquivo_vazio(self, tmp_path):
        """Arquivo sem nenhum título deve lançar ValueError."""
        p = tmp_path / "vazio.txt"
        p.write_text("", encoding="latin-1")
        with pytest.raises(ValueError, match="Nenhum título"):
            parse_anbima_txt(str(p))

    def test_arquivo_so_cabecalho(self, tmp_path):
        """Arquivo com apenas o cabeçalho e sem dados deve lançar ValueError."""
        p = tmp_path / "cabecalho.txt"
        p.write_text(
            "ANBIMA - Associação Brasileira das Entidades dos Mercados Financeiro e de Capitais\n"
            "Titulo@Data Referencia@Codigo SELIC@Data Base/Emissao@Data Vencimento@"
            "Tx. Compra@Tx. Venda@Tx. Indicativas@PU@Desvio padrao@"
            "Interv. Ind. Inf. (D0)@Interv. Ind. Sup. (D0)@Interv. Ind. Inf. (D+1)@"
            "Interv. Ind. Sup. (D+1)@Criterio\n",
            encoding="latin-1"
        )
        with pytest.raises(ValueError, match="Nenhum título"):
            parse_anbima_txt(str(p))

    def test_arquivo_com_tipo_nao_suportado(self, tmp_path):
        """
        Arquivo com apenas NTN-B (não suportado) deve lançar ValueError.
        NTN-B é indexada ao IPCA — fora do escopo pré-fixado deste desafio.
        """
        p = tmp_path / "ntnb.txt"
        p.write_text(
            "ANBIMA - Teste\n"
            "Titulo@Data Referencia@Codigo SELIC@Data Base/Emissao@Data Vencimento@"
            "Tx. Compra@Tx. Venda@Tx. Indicativas@PU@Desvio padrao@"
            "Interv. Ind. Inf. (D0)@Interv. Ind. Sup. (D0)@Interv. Ind. Inf. (D+1)@"
            "Interv. Ind. Sup. (D+1)@Criterio\n"
            "NTN-B@20260601@420000@20060517@20350515@6,21@6,20@6,21@3500,00@0,01@"
            "6,10@6,32@6,11@6,31@Calculado\n",
            encoding="latin-1"
        )
        with pytest.raises(ValueError, match="Nenhum título"):
            parse_anbima_txt(str(p))

    def test_pu_malformado(self, tmp_path):
        """PU com formato inválido deve lançar ValueError com número da linha."""
        p = tmp_path / "pu_invalido.txt"
        p.write_text(
            "ANBIMA - Teste\n"
            "Titulo@Data Referencia@Codigo SELIC@Data Base/Emissao@Data Vencimento@"
            "Tx. Compra@Tx. Venda@Tx. Indicativas@PU@Desvio padrao@"
            "Interv. Ind. Inf. (D0)@Interv. Ind. Sup. (D0)@Interv. Ind. Inf. (D+1)@"
            "Interv. Ind. Sup. (D+1)@Criterio\n"
            "LTN@20260601@100000@20230106@20260701@14,3883@14,3711@14,3798@INVALIDO@"
            "0,005@14,25@14,53@14,26@14,55@Calculado\n",
            encoding="latin-1"
        )
        with pytest.raises(ValueError, match="Linha 3"):
            parse_anbima_txt(str(p))

    def test_data_malformada(self, tmp_path):
        """Data de vencimento com formato inválido deve lançar ValueError."""
        p = tmp_path / "data_invalida.txt"
        p.write_text(
            "ANBIMA - Teste\n"
            "Titulo@Data Referencia@Codigo SELIC@Data Base/Emissao@Data Vencimento@"
            "Tx. Compra@Tx. Venda@Tx. Indicativas@PU@Desvio padrao@"
            "Interv. Ind. Inf. (D0)@Interv. Ind. Sup. (D0)@Interv. Ind. Inf. (D+1)@"
            "Interv. Ind. Sup. (D+1)@Criterio\n"
            "LTN@20260601@100000@20230106@2026-07-01@14,3883@14,3711@14,3798@988,866252@"
            "0,005@14,25@14,53@14,26@14,55@Calculado\n",
            encoding="latin-1"
        )
        with pytest.raises(ValueError, match="Linha 3"):
            parse_anbima_txt(str(p))

    def test_datas_base_inconsistentes(self, tmp_path):
        """
        Duas linhas com datas-base diferentes devem lançar ValueError.
        O arquivo deve representar um único pregão.
        """
        p = tmp_path / "datas_mistas.txt"
        p.write_text(
            "ANBIMA - Teste\n"
            "Titulo@Data Referencia@Codigo SELIC@Data Base/Emissao@Data Vencimento@"
            "Tx. Compra@Tx. Venda@Tx. Indicativas@PU@Desvio padrao@"
            "Interv. Ind. Inf. (D0)@Interv. Ind. Sup. (D0)@Interv. Ind. Inf. (D+1)@"
            "Interv. Ind. Sup. (D+1)@Criterio\n"
            "LTN@20260601@100000@20230106@20260701@14,38@14,37@14,37@988,87@"
            "0,005@14,25@14,53@14,26@14,55@Calculado\n"
            "LTN@20260602@100000@20230106@20261001@14,02@13,97@14,00@956,26@"
            "0,002@13,81@14,15@13,85@14,19@Calculado\n",
            encoding="latin-1"
        )
        with pytest.raises(ValueError, match="inconsistente"):
            parse_anbima_txt(str(p))
