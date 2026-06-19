"""
conftest.py
-----------
Arquivo de configuração global do pytest para o projeto bootstrapping.

O pytest descobre e carrega este arquivo automaticamente antes de qualquer
teste, sem necessidade de importá-lo explicitamente. Tudo definido aqui
fica disponível para todos os arquivos de teste da pasta.

Por que usar conftest.py em vez de definir fixtures em cada arquivo?
- Evita duplicação: HOLIDAYS_PATH e a fixture `holidays` seriam repetidos
  em test_calendar.py, test_bootstrap.py etc.
- Ponto único de verdade: se o arquivo de feriados mudar de nome ou local,
  corrigimos aqui e todos os testes se atualizam automaticamente.
- Convenção do pytest: é o mecanismo oficial para compartilhar fixtures,
  plugins e configurações entre módulos de teste.

Hierarquia de descoberta do conftest.py:
  O pytest sobe a árvore de diretórios procurando conftest.py a partir
  do arquivo de teste. Um conftest.py em tests/ afeta apenas tests/.
  Um conftest.py na raiz do projeto afetaria todos os subdiretórios.
  Colocamos aqui (em tests/) porque as fixtures são específicas de teste.
"""

import os
import pytest
import sys

# ---------------------------------------------------------------------------
# Caminhos de dados
# ---------------------------------------------------------------------------

# pathlib seria mais moderno, mas os.path funciona em qualquer Python 3.x
# e é mais explícito para quem está aprendendo a estrutura de diretórios.
#
# __file__  → .../bootstrapping/tests/conftest.py
# dirname   → .../bootstrapping/tests/
# join(..)  → .../bootstrapping/
# join(xls) → .../bootstrapping/feriados_nacionais_AMBIMA.xls
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOLIDAYS_PATH = os.path.join(PROJECT_ROOT, "feriados_nacionais_AMBIMA.xls")

# Adicionamos src/ ao sys.path para que todos os arquivos de teste possam
# importar os módulos do projeto com `from calendar_utils import ...`
# sem precisar de `sys.path.insert` repetido em cada arquivo de teste.

sys.path.insert(0, os.path.join(PROJECT_ROOT, "src"))


# ---------------------------------------------------------------------------
# Fixture compartilhada: calendário de feriados
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def holidays():
    """
    Carrega o frozenset de feriados da ANBIMA uma única vez por sessão.

    Por que scope="session" e não scope="module"?
    - "session": o arquivo .xls é lido uma única vez para toda a execução
      do pytest, independente de quantos módulos de teste usem esta fixture.
      É a opção mais eficiente para dados de referência imutáveis.
    - "module": leria o arquivo uma vez por arquivo de teste — aceitável,
      mas desnecessariamente repetitivo quando temos múltiplos test_*.py.
    - "function": leria a cada teste — correto para fixtures com estado
      mutável, mas frozenset é imutável, então seria puro desperdício de I/O.

    A fixture é declarada aqui (conftest.py) e não em test_calendar.py
    porque test_bootstrap.py também precisará dela para re-precificação.
    """
    from calendar_utils import load_holidays
    return load_holidays(HOLIDAYS_PATH)


# ---------------------------------------------------------------------------
# Fixture utilitária: caminho do arquivo de feriados
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def holidays_filepath():
    """
    Expõe o caminho do arquivo de feriados para testes que precisam
    testar o próprio comportamento de load_holidays() com caminhos
    inválidos ou alternativos.

    Separado da fixture `holidays` para que possamos testar
    FileNotFoundError sem depender do arquivo real.
    """
    return HOLIDAYS_PATH
