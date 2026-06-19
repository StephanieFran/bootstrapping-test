"""
main.py
-------
Ponto de entrada da solução de bootstrapping da curva zero-cupom.

Uso:
    python main.py                            # usa os arquivos padrão do projeto
    python main.py --txt data/outro.txt       # arquivo TXT alternativo
    python main.py --feriados outro_cal.xls   # calendário alternativo
    python main.py --help                     # exibe ajuda

Saída:
    JSON no stdout com a curva zero-cupom e o erro de re-precificação,
    compatível com o formato esperado no enunciado do desafio.

Exemplo de saída:
    {
        "data_base": "2026-06-01",
        "erro_reprecificacao": 0.0,
        "curva": [
            {"data": "2026-07-01", "du": 21, "prazo_anos": 0.0833,
            "fator_desconto": 0.988866, "taxa_spot": 0.143798},
            ...
        ]
    }
"""

import argparse
import json
import sys
import os

# Adicionar src/ ao path para que os módulos sejam encontrados
# sem necessidade de instalar o pacote via pip.
# Em produção, isso seria resolvido com pyproject.toml + pip install -e .
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from calendar_utils import load_holidays
from parser import parse_anbima_txt
from bootstrap import bootstrapping


# ---------------------------------------------------------------------------
# Caminhos padrão (relativos à raiz do projeto)
# ---------------------------------------------------------------------------

RAIZ = os.path.dirname(os.path.abspath(__file__))
TXT_PADRAO       = os.path.join(RAIZ, "data", "anbima_20260601.txt")
FERIADOS_PADRAO  = os.path.join(RAIZ, "feriados_nacionais_AMBIMA.xls")


# ---------------------------------------------------------------------------
# Serialização do resultado para JSON
# ---------------------------------------------------------------------------

def resultado_para_dict(resultado) -> dict:
    """
    Converte ResultadoBootstrap para dict serializável por json.dumps.

    Por que não usar dataclasses.asdict()?
    dataclasses.asdict() converte recursivamente todos os campos,
    incluindo objetos date — que não são serializáveis por json.dumps
    por padrão. Preferimos controlar a formatação explicitamente:
    datas como string ISO 8601, floats com casas fixas conforme enunciado.
    """
    return {
        "data_base": resultado.data_base.isoformat(),
        "erro_reprecificacao": resultado.erro_reprecificacao,
        "curva": [
            {
                "data":           v.data.isoformat(),
                "du":             v.du,
                "prazo_anos":     v.prazo_anos,
                "fator_desconto": v.fator_desconto,
                "taxa_spot":      v.taxa_spot,
            }
            for v in resultado.curva
        ],
    }


# ---------------------------------------------------------------------------
# Argumentos de linha de comando
# ---------------------------------------------------------------------------

def criar_parser_args() -> argparse.ArgumentParser:
    """
    Define os argumentos aceitos pelo programa.

    Por que argparse e não sys.argv manual?
    argparse gera --help automaticamente, valida tipos e produz mensagens
    de erro padronizadas — sem código extra.
    """
    p = argparse.ArgumentParser(
        description="Bootstrapping da curva zero-cupom a partir de títulos públicos brasileiros (ANBIMA).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
            Exemplos:
                python main.py
                python main.py --txt data/anbima_20260601.txt
                python main.py --txt data/anbima_20260601.txt --feriados feriados_nacionais_AMBIMA.xls
        """,
    )
    p.add_argument(
        "--txt",
        default=TXT_PADRAO,
        metavar="ARQUIVO",
        help=f"Arquivo TXT de títulos da ANBIMA (padrão: {TXT_PADRAO})",
    )
    p.add_argument(
        "--feriados",
        default=FERIADOS_PADRAO,
        metavar="ARQUIVO",
        help=f"Arquivo XLS de feriados da ANBIMA (padrão: {FERIADOS_PADRAO})",
    )
    p.add_argument(
        "--indent",
        type=int,
        default=2,
        metavar="N",
        help="Indentação do JSON de saída (padrão: 2, use 0 para minificado)",
    )
    return p


# ---------------------------------------------------------------------------
# Execução principal
# ---------------------------------------------------------------------------

def main() -> int:
    """
    Orquestra o pipeline completo:
        1. Parse dos argumentos de linha de comando
        2. Carregamento do calendário de feriados
        3. Leitura e parse do TXT da ANBIMA
        4. Bootstrapping da curva zero-cupom
        5. Serialização e impressão do resultado em JSON

    Retorna o código de saída (0 = sucesso, 1 = erro).
    Erros operacionais são impressos em stderr para não contaminar
    o JSON que vai para stdout — isso é importante se a saída for
    redirecionada para um arquivo ou pipeline.
    """
    args = criar_parser_args().parse_args()

    # --- Etapa 1: Carregar feriados ---
    print(f"[1/3] Carregando feriados: {args.feriados}", file=sys.stderr)
    try:
        holidays = load_holidays(args.feriados)
    except (FileNotFoundError, ValueError) as e:
        print(f"Erro ao carregar feriados: {e}", file=sys.stderr)
        return 1

    # --- Etapa 2: Ler e parsear o TXT da ANBIMA ---
    print(f"[2/3] Lendo títulos:       {args.txt}", file=sys.stderr)
    try:
        data_base, titulos = parse_anbima_txt(args.txt)
    except (FileNotFoundError, ValueError) as e:
        print(f"Erro ao ler arquivo TXT: {e}", file=sys.stderr)
        return 1

    print(f"       Data-base: {data_base}", file=sys.stderr)
    print(f"       Títulos:   {len(titulos)} ({', '.join(t.tipo for t in titulos)})", file=sys.stderr)

    # --- Etapa 3: Bootstrapping ---
    print(f"[3/3] Executando bootstrapping...", file=sys.stderr)
    try:
        resultado = bootstrapping(titulos, holidays, data_base)
    except ValueError as e:
        print(f"Erro no bootstrapping: {e}", file=sys.stderr)
        return 1

    print(
        f"       Erro de re-precificação: {resultado.erro_reprecificacao:.2e} "
        f"({'OK' if resultado.erro_reprecificacao < 1e-4 else 'FALHA'})",
        file=sys.stderr,
    )

    # --- Saída: JSON para stdout ---
    saida = resultado_para_dict(resultado)
    indent = args.indent if args.indent > 0 else None
    print(json.dumps(saida, indent=indent, ensure_ascii=False))

    return 0


if __name__ == "__main__":
    sys.exit(main())
