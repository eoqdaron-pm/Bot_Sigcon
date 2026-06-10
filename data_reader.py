import os
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import PatternFill

def load_data(filepath):
    """Lê os dados da planilha e retorna um DataFrame."""
    try:
        # Pular linhas vazias e remover possíveis espaços nos nomes das colunas
        # Usando dtype=str para forçar a leitura de TUDO como texto puro,
        # prevenindo que o pandas corte zeros à esquerda (ex: CPF 012... vira 12...)
        df = pd.read_excel(filepath, dtype=str)
        df.columns = df.columns.str.strip()
        return df
    except Exception as e:
        print(f"Erro ao carregar planilha: {e}")
        return pd.DataFrame()

def log_status_in_excel(filepath, row_index, col_name, status_msg, is_error=False):
    """
    Escreve uma mensagem de status em uma coluna específica.
    Pinta de verde (sucesso) ou vermelho (erro).
    """
    try:
        wb = load_workbook(filepath)
        ws = wb.active
        
        # Procurar a coluna na primeira linha
        max_col = ws.max_column
        status_col = None
        for col in range(1, max_col + 1):
            if ws.cell(row=1, column=col).value == col_name:
                status_col = col
                break
                
        # Se não encontrou, cria
        if status_col is None:
            status_col = max_col + 1
            ws.cell(row=1, column=status_col).value = col_name
            
        excel_row = row_index + 2
        ws.cell(row=excel_row, column=status_col).value = status_msg
        
        temp_filepath = filepath + ".tmp"
        wb.save(temp_filepath)
        
        # Substitui o arquivo de forma segura (atômica)
        if os.path.exists(filepath):
            os.remove(filepath)
        os.rename(temp_filepath, filepath)
        
    except PermissionError:
        print(f"ERRO DE PERMISSÃO: O arquivo '{filepath}' está aberto no Excel! Feche o arquivo para que o robô consiga salvar os status sem corromper.")
        if 'temp_filepath' in locals() and os.path.exists(temp_filepath):
            os.remove(temp_filepath)
    except Exception as e:
        print(f"Erro ao salvar status no Excel: {e}")
        if 'temp_filepath' in locals() and os.path.exists(temp_filepath):
            os.remove(temp_filepath)

# Mantém a função antiga por compatibilidade, mas redireciona para a nova
def log_error_in_excel(filepath, row_index, error_msg):
    log_status_in_excel(filepath, row_index, "Status do Bot", error_msg, is_error=True)
