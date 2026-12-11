"""Exportação integral: CSV por pedido e PDF executivo, com escopo explícito."""
import csv
import io
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether
from reportlab.graphics.shapes import Drawing, String, Rect

from .analytics import MODEL_LABELS

FONT_DIR = Path(__file__).resolve().parent / 'assets'
pdfmetrics.registerFont(TTFont('PD-Regular', str(FONT_DIR / 'DejaVuSans.ttf')))
pdfmetrics.registerFont(TTFont('PD-Bold', str(FONT_DIR / 'DejaVuSans-Bold.ttf')))

NAVY = colors.HexColor('#172c3b')
TEAL = colors.HexColor('#237d69')
ORANGE = colors.HexColor('#ad5128')
MUTED = colors.HexColor('#617481')
LINE = colors.HexColor('#dfe5e7')
PALE = colors.HexColor('#f3f7f7')


def safe_cell(value):
    """Preserva texto como texto ao abrir CSV em aplicativos de planilha."""
    if value is None:
        return ''
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def build_csv(data, analytics):
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, delimiter=';', lineterminator='\r\n')
    fields = ['analise_id', 'modo', 'posicao_prioridade', 'pedido_id', 'cidade_vendedor', 'cidade_cliente',
              'categoria', 'distancia_km', 'prioridade', 'resultado_real_atraso',
              'modelos_com_risco', 'modelos_disponiveis', 'divergencia_decisao', 'amplitude_probabilidade_pp']
    for key in MODEL_LABELS:
        fields += [f'{key}_probabilidade', f'{key}_limiar', f'{key}_previsao_atraso']
    writer.writerow(fields)
    for index in analytics['priority_order']:
        row, result = analytics['orders'][index], data['resultados'][index]
        raw = result.get('input', {})
        values = [data['analysis_id'], 'SIMULADO' if data.get('demo_mode') else 'API', row['rank'], row['pedido_id'],
                  raw.get('seller_city'), raw.get('customer_city'), raw.get('category_name'), raw.get('distance_km'),
                  row['priority'], row['actual'], row['votes'], row['voter_count'],
                  int(row['disagreement']) if row['comparable'] else '', row['spread'] * 100 if row['comparable'] else '']
        for key in MODEL_LABELS:
            model = row['predictions'].get(key)
            values += [model['probability'], model['decision_threshold'], model['prediction']] if model else ['', '', '']
        writer.writerow([safe_cell(value) for value in values])
    return ('\ufeff' + stream.getvalue()).encode('utf-8')


def pct(value):
    return '-' if value is None else f'{value * 100:.1f}%'.replace('.', ',')


def num(value):
    return '-' if value is None else f'{value:.1f}'.replace('.', ',')


def build_pdf(data, analytics):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=(210 * mm, 297 * mm), rightMargin=18 * mm, leftMargin=18 * mm,
                            topMargin=23 * mm, bottomMargin=20 * mm, title='Predict Delivery - Relatório de análise',
                            author='Predict Delivery')
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='ReportTitle', fontName='PD-Bold', fontSize=26, leading=30, textColor=NAVY, spaceAfter=12))
    styles.add(ParagraphStyle(name='ReportH2', fontName='PD-Bold', fontSize=15, leading=19, textColor=NAVY, spaceBefore=12, spaceAfter=9))
    styles.add(ParagraphStyle(name='ReportBody', fontName='PD-Regular', fontSize=9, leading=13, textColor=MUTED, spaceAfter=8))
    styles.add(ParagraphStyle(name='Cell', fontName='PD-Regular', fontSize=8, leading=10, textColor=NAVY))
    styles.add(ParagraphStyle(name='Small', fontName='PD-Regular', fontSize=7.5, leading=11, textColor=MUTED, spaceAfter=6))
    styles.add(ParagraphStyle(name='Metric', fontName='PD-Bold', fontSize=20, leading=24, textColor=NAVY))
    P = lambda text, style='ReportBody': Paragraph(escape(str(text)), styles[style])
    width = doc.width
    def table(rows, widths=None, header=True):
        processed = [[P(cell, 'Cell') for cell in row] for row in rows]
        result = Table(processed, colWidths=widths, repeatRows=1 if header else 0, hAlign='LEFT')
        commands = [('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 8),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 8), ('TOPPADDING', (0, 0), (-1, -1), 7),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 7), ('LINEBELOW', (0, 0), (-1, 0), .7, LINE),
                    ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, PALE])]
        if header:
            commands += [('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e8f0f1'))]
        result.setStyle(TableStyle(commands))
        return result
    def title(text):
        return P(text, 'ReportH2')
    summary = analytics['summary']
    simulated = data.get('demo_mode', False)
    issued = datetime.now(ZoneInfo('America/Sao_Paulo')).strftime('%d/%m/%Y às %H:%M')
    story = [P('PESQUISA APLICADA À LOGÍSTICA DE ÚLTIMA MILHA', 'Small'), P('Relatório de análise\npreditiva'.replace('\n', ' '), 'ReportTitle'),
             P(f"Análise {data['analysis_id']} | Emitido em {issued} (São Paulo)"),
             P('SIMULAÇÃO - previsões de demonstração; não representam execução dos modelos.' if simulated else 'Previsões geradas pela API. Este documento resume os resultados fornecidos para a análise.'),
             Spacer(1, 8)]
    cards = [[P('Pedidos', 'Small'), P('Com risco (Árvore de Decisão)', 'Small'), P('Divergências', 'Small')],
             [P(summary['total'], 'Metric'), P(summary['delayed_count'], 'Metric'), P(summary['disagreement_count'], 'Metric')]]
    metric_table = Table(cards, colWidths=[width / 3] * 3)
    metric_table.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), PALE), ('TOPPADDING', (0, 0), (-1, -1), 8), ('BOTTOMPADDING', (0, 0), (-1, -1), 8)]))
    story += [metric_table, title('Comparação dos classificadores'),
              P(f"{summary['labeled_count']} de {summary['total']} pedidos com classe real. Métricas da amostra atual, nos limiares de cada modelo; não substituem a avaliação do conjunto de teste do TCC.")]
    observed_delays = sum(row['actual'] == 1 for row in analytics['orders'])
    observed_n = summary['labeled_count']
    if observed_n:
        majority = max(observed_delays, observed_n - observed_delays) / observed_n
        story.append(P(f"Desfecho observado após a entrega: {observed_delays} atrasos e {observed_n-observed_delays} no prazo. A classe majoritária do lote teria {pct(majority)} de acurácia como referência descritiva; não é um modelo treinado.", 'Small'))
    rows = [['Modelo', 'Limiar', 'Reais', 'Precisão', 'Recall', 'F1', 'Acurácia']]
    for model in analytics['models']:
        rows.append([MODEL_LABELS.get(model['id'], model['name']), pct(model['threshold']), model['labeled_count'],
                     pct(model['precision']), pct(model['recall']), pct(model['f1']), pct(model['accuracy'])])
    story += [table(rows, [width * p for p in (.26, .12, .1, .13, .13, .12, .14)]),
              P('Classe positiva: atraso. "-" indica métrica indisponível ou denominador zero. Compare também a cobertura de resultados reais de cada modelo.', 'Small')]
    story += [PageBreak(), title('Onde cada modelo acertou e errou'),
              P('Linhas: observado. Colunas: previsão. VP/VN = verdadeiros positivos/negativos; FP/FN = falsos positivos/negativos. Positivo significa atraso; negativo, entrega no prazo.'),
              _matrices(analytics['models'], width)]
    if len(analytics['models']) > 4:
        story.append(PageBreak())
    story += [title('Concordância entre classificadores'),
              P('Concordância compara decisões binárias nos limiares próprios. N considera apenas pedidos disponíveis em ambos os modelos. Consenso não comprova acerto; votos não alteram a decisão principal da Árvore de Decisão.')]
    pairs = [['Par de modelos', 'Comparados', 'Discordâncias', 'Concordância']]
    for pair in analytics['pairs']:
        pairs.append([f"{MODEL_LABELS.get(pair['a'], pair['a'])} / {MODEL_LABELS.get(pair['b'], pair['b'])}",
                      pair['compared'], pair['disagreements'], pct(pair['agreement'])])
    story += [table(pairs, [width * .49, width * .17, width * .17, width * .17])]
    story += [PageBreak(), title('Fila de acompanhamento prioritário'),
              P('Ordenação: probabilidade da Árvore de Decisão decrescente; em empate, posição original. O resultado real nunca é usado na priorização.'),
              P('Faixas: Crítica a partir de 81%; Alta a partir de 61%; Atenção do limiar da Árvore de Decisão até 61%; Acompanhamento abaixo do limiar. Estas são regras de apresentação, não categorias treinadas.')]
    queue = [['Posição / pedido', 'Destino', 'Risco principal', 'Prioridade']]
    for index in analytics['priority_order'][:12]:
        row, result = analytics['orders'][index], data['resultados'][index]
        queue.append([f"{row['rank']} / #{row['pedido_id']}", result.get('input', {}).get('customer_city', '-'),
                      pct(row['probability']), row['priority']])
    story += [table(queue, [width * .20, width * .36, width * .22, width * .22]),
              P(f"Exibidos os primeiros {min(12, len(analytics['orders']))} pedidos. O CSV exportado contém a fila completa, os quatro classificadores e suas decisões.", 'Small'),
              title('Casos com decisões divergentes')]
    disagreements = sorted((row for row in analytics['orders'] if row['disagreement']), key=lambda row: (-row['spread'], row['index']))
    if disagreements:
        rows = [['Pedido', 'Votos de atraso', 'Amplitude']]
        for row in disagreements[:6]:
            rows.append([f"#{row['pedido_id']}", f"{row['votes']} / {row['voter_count']}", f"{num(row['spread'] * 100)} p.p."])
        story += [table(rows, [width * .30, width * .40, width * .30])]
    else:
        story.append(P('Nenhum caso com decisões divergentes entre os classificadores disponíveis. Com menos de dois modelos, não é possível medir concordância.'))
    story += [PageBreak(), title('Metodologia e limites de interpretação'),
              P('1. Momento da inferência', 'ReportH2'),
              P('Os dados de compra, pacote, origem, destino, coleta e prazo estimado são transformados em variáveis disponíveis até a coleta pela transportadora. A classe real serve somente para avaliar os resultados.'),
              P('2. Modelos e preparação dos dados', 'ReportH2'),
              P('A Árvore de Decisão é o classificador principal. XGBoost, MLP e Random Forest são comparadores. Árvore de Decisão, XGBoost e Random Forest usam 23 entradas sem normalização. O MLP usa 27 entradas e o StandardScaler do treino. Em pedidos brutos, os quatro modelos atualizados consultam o calendário histórico fornecido, sem extrapolar datas. Cada artefato utiliza suas colunas, scaler e encodings. Não há média das probabilidades nem votação para substituir a previsão principal.'),
              P('3. Avaliação científica', 'ReportH2'),
              P('Precisão = VP/(VP+FP); recall = VP/(VP+FN); F1 = 2VP/(2VP+FP+FN); acurácia = (VP+VN)/N. Pedidos sem classe real são excluídos apenas da avaliação. Métricas são recalculadas dos resultados, sem aceitar indicadores pré-calculados enviados pelo navegador.'),
              P('4. Divergência e priorização', 'ReportH2'),
              P('Há divergência quando pelo menos dois classificadores estão disponíveis e nem todos tomam a mesma decisão. Amplitude = maior menos menor probabilidade; modelos podem ter calibrações distintas. Esse valor não é uma medida validada de incerteza. A fila é apoio à revisão humana, sem garantia de economia ou prevenção de atrasos.'),
              P('5. Escopo deste relatório', 'ReportH2'),
              P(f"Lote integral com {summary['total']} pedidos. Filtros e paginação da interface não alteram a exportação. O PDF mostra até 12 prioridades e 6 divergências; o CSV reúne todos os pedidos. Os resultados permanecem no navegador; lotes grandes usam armazenamento local com validade de 24 horas e acesso vinculado à sessão. Os endpoints não persistem histórico no servidor."),
              Spacer(1, 12), P('Para a defesa: apresente a origem e a separação temporal do conjunto de teste no trabalho escrito.', 'Small')]
    def decorate(canvas, document):
        canvas.saveState()
        canvas.setFillColor(NAVY)
        canvas.setFont('PD-Bold', 9)
        canvas.drawString(18 * mm, 282 * mm, 'P / PREDICT DELIVERY')
        canvas.setFillColor(MUTED)
        canvas.setFont('PD-Regular', 7)
        canvas.drawRightString(192 * mm, 282 * mm, 'SIMULAÇÃO' if simulated else 'RELATÓRIO DE ANÁLISE')
        canvas.setStrokeColor(LINE)
        canvas.line(18 * mm, 277 * mm, 192 * mm, 277 * mm)
        canvas.line(18 * mm, 15 * mm, 192 * mm, 15 * mm)
        canvas.drawString(18 * mm, 11 * mm, 'TCC | Machine Learning aplicado à logística')
        canvas.drawRightString(192 * mm, 11 * mm, f'Página {document.page}')
        canvas.restoreState()
    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buffer.getvalue()


def _matrices(models, width):
    h = 160
    drawing = Drawing(width, h * ((len(models) + 1) // 2))
    card_w = width / 2
    for index, model in enumerate(models):
        x = index % 2 * card_w
        y = drawing.height - (index // 2 + 1) * h
        drawing.add(String(x + 6, y + 143, MODEL_LABELS.get(model['id'], model['name']), fontName='PD-Bold', fontSize=9, fillColor=NAVY))
        drawing.add(String(x + 6, y + 128, f"{model['labeled_count']} resultados reais | limiar {pct(model['threshold'])}", fontName='PD-Regular', fontSize=7, fillColor=MUTED))
        for position, (key, label) in enumerate([('tn', 'VN'), ('fp', 'FP'), ('fn', 'FN'), ('tp', 'VP')]):
            cx = x + 65 + position % 2 * 66
            cy = y + 12 + (1 - position // 2) * 43
            drawing.add(Rect(cx, cy, 62, 39, fillColor=PALE if key in ('tp', 'tn') else colors.HexColor('#fff0e7'), strokeColor=None))
            drawing.add(String(cx + 31, cy + 22, str(model[key]) if model['labeled_count'] else '-', textAnchor='middle', fontName='PD-Bold', fontSize=14, fillColor=NAVY))
            drawing.add(String(cx + 31, cy + 8, label, textAnchor='middle', fontName='PD-Regular', fontSize=7, fillColor=MUTED))
        drawing.add(String(x + 95, y + 106, 'Prev. no prazo', textAnchor='middle', fontName='PD-Regular', fontSize=7, fillColor=MUTED))
        drawing.add(String(x + 160, y + 106, 'Prev. atraso', textAnchor='middle', fontName='PD-Regular', fontSize=7, fillColor=MUTED))
        drawing.add(String(x + 5, y + 69, 'Real no prazo', fontName='PD-Regular', fontSize=7, fillColor=MUTED))
        drawing.add(String(x + 5, y + 28, 'Real atraso', fontName='PD-Regular', fontSize=7, fillColor=MUTED))
    return drawing
