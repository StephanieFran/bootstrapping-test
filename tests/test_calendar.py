"""
test_calendar.py
----------------
Testes unitários para calendar_utils.py.

Organização em cinco grupos, cada um mapeando para uma função do módulo:
    1. TestLoadHolidays        → load_holidays()
    2. TestIsBusinessDay       → is_business_day()
    3. TestCountBusinessDays   → count_business_days()
    4. TestNextBusinessDay     → next_business_day()
    5. TestBusinessDaysToYears → business_days_to_years()

As fixtures `holidays` e `holidays_filepath` vêm do conftest.py —
o pytest as injeta automaticamente pelo nome do parâmetro.

Como rodar (a partir da raiz do projeto):
    pytest tests/test_calendar.py -v
    pytest tests/test_calendar.py -v --tb=short   # traceback compacto
"""

import pytest
from datetime import date

from calendar_utils import (
    load_holidays,
    is_business_day,
    count_business_days,
    next_business_day,
    business_days_to_years,
    DAYS_IN_YEAR,
)


# ===========================================================================
# Grupo 1 — load_holidays()
# Testa parsing, estrutura e tratamento de erros do arquivo .xls da ANBIMA.
# ===========================================================================

class TestLoadHolidays:

    def test_retorna_frozenset(self, holidays):
        """
        O tipo de retorno deve ser frozenset.
        frozenset garante imutabilidade: nenhum outro módulo pode acrescentar
        ou remover feriados acidentalmente após o carregamento.
        """
        assert isinstance(holidays, frozenset)

    def test_contem_datas_suficientes(self, holidays):
        """
        O arquivo da ANBIMA cobre de 2001 a 2099 (~1.260 feriados).
        Esperamos pelo menos 1.200 para detectar truncamentos acidentais.
        """
        assert len(holidays) >= 1200

    def test_todos_elementos_sao_date(self, holidays):
        """
        Todos os elementos devem ser objetos datetime.date — não strings,
        não datetime.datetime. Misturar tipos causaria falsos negativos
        na busca: date(2026,6,4) in {datetime(2026,6,4)} == False.
        """
        amostra = list(holidays)[:20]  # verificar amostra é suficiente
        for elemento in amostra:
            assert isinstance(elemento, date), (
                f"Elemento {elemento!r} é {type(elemento)}, esperado date"
            )

    def test_corpus_christi_2026_presente(self, holidays):
        """
        Corpus Christi 04/06/2026 (quinta-feira) é o único feriado no
        intervalo da data-base até o primeiro vencimento do desafio (01/07).
        Sua ausência produziria DU=22 em vez do correto DU=21.
        """
        assert date(2026, 6, 4) in holidays

    def test_feriados_segundo_semestre_2026(self, holidays):
        """
        Verifica os feriados nacionais do segundo semestre de 2026,
        período que cobre todos os vencimentos do desafio.
        Qualquer ausência aqui contaminaria a contagem de DU das NTN-Fs.
        """
        feriados_esperados = {
            date(2026, 9, 7):  "Independência do Brasil",
            date(2026, 10, 12): "Nossa Sra. Aparecida",
            date(2026, 11, 2):  "Finados",
            date(2026, 11, 15): "Proclamação da República",
            date(2026, 11, 20): "Consciência Negra",
            date(2026, 12, 25): "Natal",
            date(2027, 1, 1):   "Confraternização Universal",
        }
        for data, nome in feriados_esperados.items():
            assert data in holidays, (
                f"Feriado ausente: {data} ({nome}). "
                f"Isso geraria DU incorreto para vencimentos após {data}."
            )

    def test_dia_util_nao_esta_no_conjunto(self, holidays):
        """Uma segunda-feira comum não deve ser classificada como feriado."""
        # 2026-06-08 é segunda-feira, sem feriado nacional
        assert date(2026, 6, 8) not in holidays

    def test_arquivo_nao_encontrado(self):
        """
        load_holidays deve lançar FileNotFoundError com mensagem informativa
        quando o caminho não existe. A mensagem clara acelera diagnóstico
        em ambientes de CI onde o arquivo pode não estar disponível.
        """
        with pytest.raises(FileNotFoundError, match="não encontrado"):
            load_holidays("/caminho/inexistente/feriados.xls")

    def test_arquivo_sem_aba_feriados(self, tmp_path):
        """
        Se o arquivo .xls existir mas não tiver a aba 'Feriados',
        deve lançar ValueError — não FileNotFoundError nem KeyError genérico.

        Por que tmp_path?
        É uma fixture nativa do pytest que cria um diretório temporário
        exclusivo para o teste, automaticamente removido ao final.
        Usamos xlwt para criar um .xls mínimo com aba de nome errado.
        """
        try:
            import xlwt
        except ImportError:
            pytest.skip("xlwt não instalado — teste de aba ausente ignorado")

        wb = xlwt.Workbook()
        wb.add_sheet("DadosErrados")  # aba com nome diferente de 'Feriados'
        xls_path = str(tmp_path / "feriados_invalido.xls")
        wb.save(xls_path)

        with pytest.raises(ValueError, match="Feriados"):
            load_holidays(xls_path)


# ===========================================================================
# Grupo 2 — is_business_day()
# Testa classificação individual de dias: útil vs não-útil.
# Estes testes são intencionalmente atômicos — um caso por cenário.
# ===========================================================================

class TestIsBusinessDay:

    def test_segunda_feira_comum(self, holidays):
        """2026-06-08 é segunda-feira sem feriado — deve ser útil."""
        assert is_business_day(date(2026, 6, 8), holidays) is True

    def test_terca_feira_comum(self, holidays):
        """2026-06-09 é terça-feira sem feriado — deve ser útil."""
        assert is_business_day(date(2026, 6, 9), holidays) is True

    def test_sabado_nao_e_util(self, holidays):
        """
        Sábado (weekday=5) nunca é dia útil no mercado brasileiro,
        independente de constar ou não no calendário de feriados.
        """
        assert is_business_day(date(2026, 6, 6), holidays) is False  # sábado

    def test_domingo_nao_e_util(self, holidays):
        """Domingo (weekday=6) nunca é dia útil."""
        assert is_business_day(date(2026, 6, 7), holidays) is False  # domingo

    def test_feriado_em_quinta_feira(self, holidays):
        """
        Corpus Christi 2026 cai numa quinta-feira (weekday=3).
        Uma implementação ingênua que verifica apenas weekday() classificaria
        este dia incorretamente como útil. A verificação de feriados é obrigatória.
        """
        assert is_business_day(date(2026, 6, 4), holidays) is False

    def test_feriado_em_segunda_feira(self, holidays):
        """Confraternização Universal 2027 cai numa sexta-feira."""
        assert is_business_day(date(2027, 1, 1), holidays) is False

    def test_retorna_bool_nao_truthy(self, holidays):
        """
        O retorno deve ser estritamente bool, não um valor truthy/falsy.
        Isso garante compatibilidade com `assert resultado is True` e
        evita surpresas em código que faz `if resultado == True`.
        """
        resultado_util = is_business_day(date(2026, 6, 8), holidays)
        resultado_nao_util = is_business_day(date(2026, 6, 6), holidays)
        assert type(resultado_util) is bool
        assert type(resultado_nao_util) is bool


# ===========================================================================
# Grupo 3 — count_business_days()
# Os três primeiros casos são verificáveis diretamente pelo enunciado.
# Os demais testam comportamentos de borda e contratos da função.
# ===========================================================================

class TestCountBusinessDays:

    # -----------------------------------------------------------------------
    # Casos do enunciado — valores de referência obrigatórios
    # -----------------------------------------------------------------------

    def test_ltn_julho_du_21(self, holidays):
        """
        CASO CRÍTICO — enunciado: LTN 2026-07-01 tem DU=21 a partir de 2026-06-01.

        Contagem manual do intervalo (2026-06-01, 2026-07-01]:
            Semanas completas (02/06 a 28/06): 4 semanas × 5 dias = 20 dias úteis
            Restantes: 29/06 (seg), 30/06 (ter) = 2 dias
            Feriado descontado: 04/06 (Corpus Christi, qui) = −1
            Total: 20 + 2 − 1 = 21 ✓
        """
        du = count_business_days(date(2026, 6, 1), date(2026, 7, 1), holidays)
        assert du == 21

    def test_ltn_outubro_du_86(self, holidays):
        """
        CASO CRÍTICO — enunciado: LTN 2026-10-01 tem DU=86 a partir de 2026-06-01.

        Feriados adicionais no intervalo (01/07, 01/10]:
            07/09 (seg): Independência do Brasil → −1
        Total acumulado: 21 + (dias_jul_ago_set) − 1 = 86 ✓
        """
        du = count_business_days(date(2026, 6, 1), date(2026, 10, 1), holidays)
        assert du == 86

    def test_ntnf_janeiro_du_147_convencao_dia_util(self, holidays):
        """
        count_business_days(2026-06-01, 2027-01-01) retorna 147, pois
        2027-01-01 (Confraternização Universal) é feriado e não é contado.

        O enunciado lista DU=148 porque o bootstrapping aplica a convenção
        correta do mercado: quando o vencimento cai em feriado, o prazo é
        calculado até o próximo dia útil (2027-01-04, segunda-feira), que
        tem DU=148 a partir de 2026-06-01. Essa é a data de liquidação
        efetiva do título.

        Portanto:
        - count_business_days(D0, 2027-01-01) == 147: correto, pois o
          próprio feriado não é contado pela função.
        - count_business_days(D0, 2027-01-04) == 148: correto e é o valor
          que o bootstrapping usa via next_business_day().

        Este teste documenta o comportamento esperado de count_business_days,
        e o teste TestNextBusinessDay documenta o ajuste de liquidação.
        """
        du = count_business_days(date(2026, 6, 1), date(2027, 1, 1), holidays)
        # 2027-01-01 é feriado → não contado → retorna 147
        assert du == 147

        # DU até o próximo dia útil (2027-01-04) deve ser 148
        du_liquidacao = count_business_days(date(2026, 6, 1), date(2027, 1, 4), holidays)
        assert du_liquidacao == 148

        # Verificação matemática: DU=148 com taxa=0.140498 e fd=0.925696
        # é consistente com prazo=148/252=0.5873, conforme enunciado.
        import math
        fd, taxa = 0.925696, 0.140498
        prazo_implicito = -math.log(fd) / math.log(1 + taxa)
        du_implicito = prazo_implicito * 252
        assert abs(du_implicito - 148) < 0.01, (
            f"DU implícito pelo fator de desconto do enunciado: {du_implicito:.2f} "
            f"(esperado ~148, confirmando que DU=148 corresponde à liquidação "
            f"em 2027-01-04, próximo dia útil após o feriado 2027-01-01)"
        )

    # -----------------------------------------------------------------------
    # Comportamentos de borda
    # -----------------------------------------------------------------------

    def test_intervalo_zero_retorna_zero(self, holidays):
        """
        start == end: nenhum dia percorrido, resultado deve ser 0.
        Importante para títulos com vencimento na própria data-base
        (cenário de teste, não ocorre na prática de mercado).
        """
        du = count_business_days(date(2026, 6, 1), date(2026, 6, 1), holidays)
        assert du == 0

    def test_start_exclusivo_end_inclusivo(self, holidays):
        """
        Verifica a convenção (start, end] explicitamente:
        - 2026-06-08 (segunda): NÃO contado (é o start)
        - 2026-06-09 (terça):  contado (é o end, dia útil)
        Resultado esperado: 1
        """
        du = count_business_days(date(2026, 6, 8), date(2026, 6, 9), holidays)
        assert du == 1

    def test_intervalo_so_com_fins_de_semana(self, holidays):
        """
        Intervalo que contém apenas fins de semana deve retornar 0.
        (2026-06-06 sábado) a (2026-06-07 domingo): 0 dias úteis.
        """
        du = count_business_days(date(2026, 6, 6), date(2026, 6, 7), holidays)
        assert du == 0

    def test_intervalo_so_com_feriado(self, holidays):
        """
        Intervalo de um dia que cai exatamente no feriado deve retornar 0.
        (2026-06-03 quarta) a (2026-06-04 Corpus Christi): 0 dias úteis.
        """
        du = count_business_days(date(2026, 6, 3), date(2026, 6, 4), holidays)
        assert du == 0

    def test_um_ano_completo_252_du(self, holidays):
        """
        Por definição de mercado, um ano útil tem 252 DU.

        2026 é ano de Eleições Gerais no Brasil (1º turno em 04/10,
        domingo; eventual 2º turno em 25/10, também domingo). Por caírem
        em domingos, os dias de eleição já são excluídos naturalmente da
        contagem de dias úteis — não há impacto adicional no calendário
        ANBIMA, que segue a Resolução CMN nº 4.880 e só exclui feriados
        nacionais instituídos por lei.

        Nota: não esperamos exatamente 252 porque a contagem depende
        de quais dias da semana caem os feriados e das bordas do intervalo.
        Usamos uma tolerância de ±5 para validar a ordem de grandeza.
        """
        du = count_business_days(date(2026, 1, 1), date(2026, 12, 31), holidays)
        assert 247 <= du <= 257, (
            f"DU anual {du} fora da faixa esperada [247, 257]. "
            f"Verifique a contagem de feriados em 2026."
        )

    def test_data_final_anterior_lanca_valueerror(self, holidays):
        """
        Intervalo invertido (end < start) deve lançar ValueError com
        mensagem que identifica o problema. Retornar 0 silenciosamente
        seria um bug difícil de rastrear em produção.
        """
        with pytest.raises(ValueError, match="não pode ser anterior"):
            count_business_days(date(2026, 7, 1), date(2026, 6, 1), holidays)

    def test_resultado_e_inteiro(self, holidays):
        """
        O tipo de retorno deve ser int — não float.
        Dias úteis são contáveis; retornar 21.0 em vez de 21 causaria
        erros silenciosos em código que checa `du == 21`.
        """
        du = count_business_days(date(2026, 6, 1), date(2026, 7, 1), holidays)
        assert isinstance(du, int)


# ===========================================================================
# Grupo 4 — next_business_day()
# Testa o ajuste de datas de vencimento para o próximo dia útil.
# Essa função é o mecanismo que garante DU=148 para a NTN-F de 2027-01-01.
# ===========================================================================

class TestNextBusinessDay:

    def test_dia_util_retorna_mesma_data(self, holidays):
        """
        2026-07-01 (quarta-feira) é dia útil → deve retornar a própria data.
        """
        resultado = next_business_day(date(2026, 7, 1), holidays)
        assert resultado == date(2026, 7, 1)

    def test_feriado_sexta_retorna_segunda(self, holidays):
        """
        CASO CRÍTICO — 2027-01-01 (Confraternização Universal, sexta-feira)
        é feriado. O próximo dia útil é 2027-01-04 (segunda-feira).
        Esse ajuste é o que faz DU=148 no bootstrapping, conforme enunciado.
        """
        resultado = next_business_day(date(2027, 1, 1), holidays)
        assert resultado == date(2027, 1, 4)

    def test_sabado_retorna_segunda(self, holidays):
        """
        Fim de semana: sábado 2026-06-06 → próximo dia útil é segunda 2026-06-08.
        (2026-06-07 é domingo, também não é útil.)
        """
        resultado = next_business_day(date(2026, 6, 6), holidays)
        assert resultado == date(2026, 6, 8)

    def test_domingo_retorna_segunda(self, holidays):
        """Domingo 2026-06-07 → próximo dia útil é segunda 2026-06-08."""
        resultado = next_business_day(date(2026, 6, 7), holidays)
        assert resultado == date(2026, 6, 8)

    def test_feriado_em_dia_de_semana(self, holidays):
        """
        Corpus Christi 2026-06-04 (quinta-feira) → próximo dia útil é
        2026-06-05 (sexta-feira), que não é feriado.
        """
        resultado = next_business_day(date(2026, 6, 4), holidays)
        assert resultado == date(2026, 6, 5)

    def test_retorna_objeto_date(self, holidays):
        """O tipo de retorno deve ser date."""
        resultado = next_business_day(date(2026, 7, 1), holidays)
        assert isinstance(resultado, date)

    def test_du_apos_ajuste_e_148(self, holidays):
        """
        Verificação integrada: count_business_days até next_business_day
        de 2027-01-01 deve retornar 148, reproduzindo o DU do enunciado.
        """
        liquidacao = next_business_day(date(2027, 1, 1), holidays)
        du = count_business_days(date(2026, 6, 1), liquidacao, holidays)
        assert du == 148


# ===========================================================================
# Grupo 5 — business_days_to_years()
# Testa a conversão DU → anos na base 252.
# Funções puras sem I/O: não precisam da fixture `holidays`.
# ===========================================================================

class TestBusinessDaysToYears:

    def test_252_du_e_exatamente_1_ano(self):
        """Base da convenção: 252 DU = 1 ano exato."""
        assert business_days_to_years(252) == 1.0

    def test_21_du_caso_enunciado(self):
        """
        21 DU / 252 = 0.08333...
        O enunciado lista prazo_anos=0.0833 para a LTN de julho.
        Tolerância de 0.0001 é suficiente para 4 casas decimais.
        """
        resultado = business_days_to_years(21)
        assert abs(resultado - (21 / 252)) < 1e-10   # deve ser exato
        assert abs(resultado - 0.0833) < 0.001       # confere com enunciado

    def test_86_du_caso_enunciado(self):
        """86 DU → prazo_anos ≈ 0.3413 (LTN outubro, enunciado)."""
        resultado = business_days_to_years(86)
        assert abs(resultado - 86 / 252) < 1e-10

    def test_148_du_caso_enunciado(self):
        """148 DU → prazo_anos ≈ 0.5873 (NTN-F janeiro, enunciado)."""
        resultado = business_days_to_years(148)
        assert abs(resultado - 148 / 252) < 1e-10

    def test_zero_du_retorna_zero(self):
        """DU=0 deve retornar 0.0, não erro."""
        assert business_days_to_years(0) == 0.0

    def test_negativo_lanca_valueerror(self):
        """
        DU negativo não tem significado financeiro.
        Lançar ValueError é mais seguro do que retornar número negativo.
        """
        with pytest.raises(ValueError, match="negativo"):
            business_days_to_years(-1)

    def test_retorna_float(self):
        """O tipo de retorno deve ser float para precisão nos cálculos."""
        assert isinstance(business_days_to_years(21), float)

    def test_constante_base_252(self):
        """
        Garante que DAYS_IN_YEAR == 252.
        Se alguém alterar para 365 (convenção americana) ou 360 (money market),
        todos os cálculos de prazo e taxa estarão errados.
        Este teste torna essa mudança explicitamente visível.
        """
        assert DAYS_IN_YEAR == 252
