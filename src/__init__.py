"""
bootstrapping/src/__init__.py
------------------------------
Expõe a API pública do pacote.

Com este arquivo, qualquer código externo pode importar diretamente:

    from src import bootstrapping, parse_anbima_txt, load_holidays

Em vez de precisar conhecer a estrutura interna dos módulos:

    from src.bootstrap import bootstrapping
    from src.parser import parse_anbima_txt
    from src.calendar_utils import load_holidays

Por que selecionar explicitamente o que exportar?
- Deixa claro para o leitor o que é "interface pública" versus
  detalhe de implementação (ex: _forward_substitution é interno).
- Evita que importações como `from src import *` tragam funções
  privadas ou constantes de uso interno.
- É a convenção de pacotes Python bem estruturados.
"""

from .calendar_utils import load_holidays, count_business_days, next_business_day, business_days_to_years
from .parser import parse_anbima_txt, Titulo
from .bootstrap import bootstrapping, ResultadoBootstrap, Vertice

__all__ = [
    # calendar_utils
    "load_holidays",
    "count_business_days",
    "next_business_day",
    "business_days_to_years",
    # parser
    "parse_anbima_txt",
    "Titulo",
    # bootstrap
    "bootstrapping",
    "ResultadoBootstrap",
    "Vertice",
]
