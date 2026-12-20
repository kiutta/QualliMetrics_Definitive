# Preparar e abrir o QualliMetrics

## Windows

1. Instale o Google Chrome. O preparador procura Python 3.10 ou superior e, se não encontrar, tenta instalá-lo pelo WinGet (Python 3.14). Se o WinGet não estiver disponível, será necessário instalar o Python manualmente.
2. Copie a pasta do projeto para o computador Windows. Não copie a pasta `venv` do Linux; ambientes Python não são compartilháveis entre sistemas operacionais.
3. Execute `Preparar_Windows.bat` para criar o ambiente Python e instalar as dependências. Na primeira abertura, `Abrir_QualliMetrics.bat` também faz essa preparação automaticamente.
4. Abra `Abrir_QualliMetrics.bat`. A aplicação aparece numa janela própria do Chrome.
5. Como as contas foram limpas para o ambiente de teste, crie o primeiro administrador na tela de acesso.

A instalação do Python pelo WinGet e das dependências requer internet. O WinGet pode solicitar confirmação. Depois disso, a aplicação usa o banco SQLite local incluído na pasta do projeto.

## Linux

Use Python 3.10 ou superior, instale as dependências do `requirements.txt` no ambiente virtual Linux e execute `./Abrir_QualliMetrics.sh`. Não reutilize a pasta `venv` entre Linux e Windows.

## Arquivos importantes

- `Run.py`: entrada do Streamlit.
- `Launch.py`: servidor local e janela dedicada do Chrome.
- `App/Database/quallimetrics.db`: banco de teste com esquema criado e sem registros operacionais ou usuários.
- `App/Json/Config.json` e `App/Json/Specs.json`: configurações e especificações mantidas.
- `App/Reports/`: pasta vazia para relatórios futuros.
