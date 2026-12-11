"""Verificação integrada: API real, painéis, teclado, diálogos, gráficos e exportação.
Requer playwright e Chromium. QA_SCREENSHOTS salva capturas locais opcionais.
"""
from pathlib import Path
import os
import csv
import io
import itertools
import socket
import subprocess
import sys
import time

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / 'tests' / 'fixtures' / 'amostra_teste_150_pedidos.csv'
with socket.socket() as sock:
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
url = f'http://127.0.0.1:{port}'
server = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'api.api:app', '--port', str(port)], cwd=ROOT,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
output = Path(os.environ['QA_SCREENSHOTS']) if os.environ.get('QA_SCREENSHOTS') else None
if output:
    output.mkdir(parents=True, exist_ok=True)
try:
    with httpx.Client(trust_env=False, timeout=90) as client:
        for attempt in range(150):
            try:
                if client.get(url + '/health').status_code == 200:
                    break
            except httpx.ConnectError:
                time.sleep(.1)
        else:
            raise RuntimeError('A API não iniciou.')
        with sync_playwright() as p:
            options = {'headless': True}
            if os.environ.get('CHROMIUM_PATH'):
                options['executable_path'] = os.environ['CHROMIUM_PATH']
            browser = p.chromium.launch(**options)
            context = browser.new_context(viewport={'width': 1440, 'height': 1000}, locale='pt-BR', reduced_motion='reduce')
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))

            def shot(name):
                if output:
                    modal=bool(page.locator('dialog[open]').count())
                    if not modal:
                        page.evaluate('window.scrollTo(0,0)')
                    page.screenshot(path=str(output / f'{name}.png'), full_page=not modal)

            def panel(name):
                page.click('#tab-' + name)
                assert page.locator('.workspace-content > [role="tabpanel"]:visible').count() == 1
                assert page.locator('#tab-' + name).get_attribute('aria-selected') == 'true'

            def close_order():
                page.keyboard.press('Escape')
                assert not page.locator('#orderDialog').is_visible()

            def no_overflow():
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), page.evaluate("[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1 && !e.closest('.analytics-table-scroll')).slice(0,12).map(e=>[e.tagName,e.className,e.getBoundingClientRect().width])")

            # Contagens vêm do CSV atual, inclusive ao trocar de arquivo na mesma sessão.
            with CSV.open(encoding='utf-8-sig', newline='') as source:
                reader=csv.DictReader(source)
                headers=reader.fieldnames
                seed=list(reader)
            # Até navegadores com a preferência antiga usam os modelos treinados.
            page.goto(url)
            page.evaluate("localStorage.setItem('predictDeliveryAppMode','test')")
            page.reload()
            assert not page.locator('#appModeSwitch').count()
            for count in (1,7,100,203):
                stream=io.StringIO(newline='')
                writer=csv.DictWriter(stream,fieldnames=headers)
                writer.writeheader()
                stream.write('\n')  # linha vazia não é pedido
                for i,row in enumerate(itertools.islice(itertools.cycle(seed),count)):
                    row=dict(row)
                    if i==0:
                        row['customer_city']='cidade, teste'
                        row['category_name']='categoria\ncom duas linhas'
                    writer.writerow(row)
                stream.write('\n\n')
                filename=f'pedidos-{count}.csv'
                page.goto(url)
                page.click('#simulationMode')
                page.set_input_files('#csvFile',{'name':filename,'mimeType':'text/csv','buffer':stream.getvalue().encode('utf-8-sig')})
                page.wait_for_function("n => document.getElementById('csvStatus').textContent.startsWith(n+' pedido')",arg=count)
                assert page.locator('#batchSubmitButton').is_enabled()
                page.click('#batchSubmitButton')
                page.wait_for_url('**/resultado-lote.html',timeout=60000)
                current=page.evaluate("JSON.parse(sessionStorage.getItem('batchPredictionResult'))")
                assert current['demo_mode'] is False and current['input_receipt']['mode']=='api'
                assert current['total']==count
                assert current['source_file']['name']==filename and current['source_file']['order_count']==count
                assert current['input_receipt']['rows']==count
                assert current['input_receipt']['request_id']==current['source_file']['request_id']
                assert page.locator('#executiveSummary .executive-card').first.locator('strong').inner_text()==str(count)
                assert page.locator('#batchDescription').inner_text().startswith(f'{count} pedidos processados a partir do arquivo informado.')
                assert filename in page.locator('#batchDescription').inner_text()
                assert page.locator('#orderListCount').inner_text()==f'{count} de {count} pedidos'
                assert page.locator('#batchResults .order-tile').count()==min(count,12)
                panel('priority')
                assert page.locator('#queueCount').inner_text().startswith(f'{count} de {count} pedidos')
                with page.expect_request(lambda req: req.url.endswith('/reports/csv') and req.method=='POST') as sent:
                    with page.expect_download() as info:
                        page.click('[data-export="csv"]')
                assert len(sent.value.post_data_json['resultados'])==count
                exported=list(csv.DictReader(io.StringIO(Path(info.value.path()).read_text(encoding='utf-8-sig')),delimiter=';'))
                assert len(exported)==count
                if count==7:
                    # Simula totais/resumos antigos para assegurar que os painéis usem os itens atuais.
                    current['analytics']=page.evaluate('rows => DeliveryAnalytics.analyze(rows)',current.get('resultados') or current.get('results'))
                    current['analytics']['summary']['total']=150
                    page.evaluate("data=>sessionStorage.setItem('batchPredictionResult',JSON.stringify(data))",current)
                    page.goto(url+'/resultado-lote.html')
                    assert page.locator('#executiveSummary .executive-card').first.locator('strong').inner_text()=='7'
                    current['total']=150
                    page.evaluate("data=>sessionStorage.setItem('batchPredictionResult',JSON.stringify(data))",current)
                    page.goto(url+'/resultado-lote.html')
                    page.wait_for_url('**/index.html?batch_error=1')
                    assert page.locator('#batchSubmitButton').is_disabled()
                    assert page.evaluate("sessionStorage.getItem('batchPredictionResult')") is None


            # Reprodução do relato: envio de 100 não pode exibir uma resposta de 150.
            with CSV.open(encoding='utf-8-sig',newline='') as file:
                old150=client.post(url+'/predict-batch',files={'file':('amostra_teste_150_pedidos.csv',file.read().encode(),'text/csv')}).json()
            stream=io.StringIO(newline='');writer=csv.DictWriter(stream,fieldnames=headers);writer.writeheader();writer.writerows(seed[:100])
            page.goto(url);page.click('#simulationMode')
            page.set_input_files('#csvFile',{'name':'amostra_teste_100_pedidos.csv','mimeType':'text/csv','buffer':stream.getvalue().encode()})
            page.wait_for_function("document.getElementById('csvStatus').textContent.startsWith('100 pedidos')")
            page.route('**/predict-batch',lambda route:route.fulfill(status=200,content_type='application/json',body=__import__('json').dumps(old150)))
            page.click('#batchSubmitButton')
            page.wait_for_function("document.getElementById('csvStatus').classList.contains('csv-error')")
            assert '100 pedidos' in page.locator('#csvStatus').inner_text()
            assert page.evaluate("sessionStorage.getItem('batchPredictionResult')") is None
            assert page.url in (url+'/',url+'/index.html')
            page.unroute('**/predict-batch')
            page.click('#batchSubmitButton')
            page.wait_for_url('**/resultado-lote.html')
            assert page.locator('#executiveSummary .executive-card').first.locator('strong').inner_text()=='100'
            assert '100 pedidos no CSV e 100 resultados' in page.locator('#batchReceipt').inner_text()
            if output:
                page.screenshot(path=str(output/'csv-100-confirmado.png'),full_page=True)
            # Arquivo pré-processado não pode substituir o upload bruto por um lote anterior.
            page.goto(url);page.click('#simulationMode')
            processed='customer_city_encoded,holiday_at_carrier\n'+''.join('0.1,0\n' for _ in range(100))
            page.set_input_files('#csvFile',{'name':'amostra_teste_100_pedidos.csv','mimeType':'text/csv','buffer':processed.encode()})
            page.wait_for_function("document.getElementById('csvStatus').classList.contains('csv-error')")
            assert 'já padronizadas' in page.locator('#csvStatus').inner_text()
            assert page.locator('#batchSubmitButton').is_disabled()
            assert page.evaluate("sessionStorage.getItem('batchPredictionResult')") is None

            # Troca/remoção de arquivo enquanto a leitura ocorre não restaura o total anterior.
            page.goto(url)
            page.click('#simulationMode')
            page.set_input_files('#csvFile',str(CSV))
            page.click('#removeCsv')
            assert page.locator('#csvStatus').inner_text()=='Nenhum arquivo selecionado.'
            assert page.locator('#batchSubmitButton').is_disabled()

            # Importação real na interface: todos os quatro artefatos disponíveis.
            page.goto(url)
            page.click('#simulationMode')
            page.set_input_files('#csvFile', str(CSV))
            page.click('#batchSubmitButton')
            page.wait_for_url('**/resultado-lote.html', timeout=60000)
            page.wait_for_selector('#overview')
            batch = page.evaluate("JSON.parse(sessionStorage.getItem('batchPredictionResult'))")
            analytics = batch['analytics']
            assert len(batch['resultados']) == 150
            assert page.locator('.workspace-content > [role="tabpanel"]:visible').count() == 1
            assert page.locator('.model-summary-block').count() == 4
            assert page.locator('#batchResults .order-tile').count() == 12
            assert page.locator('#orderDialogBody').inner_html() == ''  # detalhe é montado sob demanda
            assert '150' in page.locator('#executiveSummary').inner_text()
            shot('visao-geral')
            # Teclado, link direto e voltar/avançar do navegador.
            page.locator('#tab-overview').focus()
            page.keyboard.press('ArrowDown')
            assert page.locator('#comparison').is_visible()
            page.keyboard.press('Home')
            assert page.locator('#overview').is_visible()
            page.click('[data-panel-link="priority"]')
            assert page.locator('#priority').is_visible()
            page.go_back()
            assert page.locator('#overview').is_visible()
            page.go_forward()
            assert page.locator('#priority').is_visible()
            page.reload()
            assert page.locator('#priority').is_visible()
            assert page.locator('#tab-maps, #maps, #batchScatter').count() == 0
            panel('orders')
            page.locator('#batchResults .order-tile').first.press('Enter')
            assert page.locator('#orderDialog').is_visible()
            assert page.locator('#orderDialogTitle').inner_text() == 'Pedido #1'
            assert page.locator('#orders').is_visible()
            shot('pedido-diagnostico')
            page.click('#order-tab-models')
            assert page.locator('#orderDialog .model-row').count() == 4
            assert page.locator('#orderDialog .model-threshold').count() == 4
            page.click('#order-tab-factors')
            assert page.locator('#orderFactors-select option').count() == 4
            for i in range(4):
                page.select_option('#orderFactors-select', str(i))
                assert page.locator('#orderFactors [data-factor-card]:visible').count() == 1
            page.select_option('#orderFactors-select', '0')
            assert 'Árvore' in page.locator('#orderFactors [data-factor-card]:visible').inner_text()
            shot('pedido-explicacoes')
            # Glossário sobre o diálogo: busca, fechamento e foco preservam o pedido.
            page.locator('#order-view-factors [data-glossary]').click()
            page.fill('#glossarySearch', 'MLP')
            assert 'Multilayer Perceptron' in page.locator('#glossaryList').inner_text()
            page.keyboard.press('Escape')
            assert page.locator('#orderDialog').is_visible()
            assert page.locator('#order-tab-profiles').count() == 0
            page.click('#order-tab-input')
            assert page.locator('.input-data-grid dd').count() == 15
            close_order()
            # Comparação: uma matriz por vez; uma célula ativa a fila correta.
            panel('comparison')
            assert page.locator('#comparisonTable tbody tr').count() == 4
            assert page.locator('.metric-bar-row').count() == 4
            page.select_option('#comparisonMetric', 'recall')
            page.click('#subtab-modelMatrices')
            assert page.locator('.confusion-card:visible').count() == 1
            page.select_option('#matrixModel', '0')
            assert 'Árvore' in page.locator('.confusion-card:visible h4').inner_text()
            page.select_option('#matrixModel', '1')
            shot('matriz-confusao')
            xgb = next(m for m in analytics['models'] if m['id'] == 'xgboost')
            page.locator('[data-matrix-model="xgboost"][data-outcome="fp"]').click()
            assert page.locator('#comparison #evaluatedOrders').is_visible()
            assert str(xgb['fp']) + ' pedidos' in page.locator('#evaluatedTitle').inner_text()
            assert set(page.locator('#evaluatedRows td:last-child').all_text_contents()) == {'No prazo'}
            assert page.locator('#comparison #sampleProfile').count() == 1
            panel('priority')
            assert page.locator('#priorityRows tr').first.locator('td').count() == 5
            assert page.locator('#queueStatus option[value="fp"]').count() == 0
            page.click('#queueReset')
            page.fill('#queueSearch', 'cidade-que-nao-existe-12345')
            assert 'Nenhum pedido' in page.locator('#priorityRows').inner_text()
            page.click('#queueReset')
            page.select_option('#queuePageSize', '25')
            assert page.locator('#priorityRows tr').count() == 25
            page.click('#queueNext')
            assert 'Página 2' in page.locator('#queuePageLabel').inner_text()
            page.select_option('#queuePageSize', '10')
            page.click('#queueReset')
            page.select_option('#queueModel','decision_tree')
            page.select_option('#queueStatus', 'risk')
            before = page.locator('#queueCount').inner_text()
            page.locator('#priorityRows [data-open-order]').first.click()
            close_order()
            assert page.locator('#queueCount').inner_text() == before
            assert page.locator('#queueModel').input_value() == 'decision_tree'
            panel('overview')
            panel('priority')
            assert page.locator('#queueModel').input_value() == 'decision_tree'
            page.click('#queueReset')
            shot('fila-prioridades')
            # Divergências em dois blocos alternáveis.
            panel('disagreements')
            assert page.locator('#pairAgreement').is_visible()
            page.click('#subtab-divergentOrders')
            assert not page.locator('#pairAgreement').is_visible()
            page.click('#reviewDivergences')
            assert page.locator('#priority').is_visible()
            assert page.locator('#queueStatus').input_value() == 'divergent'
            assert page.locator('#queueCount').inner_text().startswith(str(analytics['summary']['disagreement_count']) + ' de')
            # Lista paginada: busca e navegação não criam 150 painéis detalhados no DOM.
            panel('orders')
            assert page.locator('#batchResults .order-tile').count() == 12
            page.click('#ordersNext')
            assert 'Página 2' in page.locator('#ordersPageLabel').inner_text()
            page.fill('#orderSearch', 'cidade-inexistente-000')
            assert 'Nenhum pedido' in page.locator('#batchResults').inner_text()
            page.fill('#orderSearch', '#150')
            assert page.locator('#batchResults .order-tile').count() == 1
            page.locator('#batchResults .order-tile').click()
            assert page.locator('#orderDialogTitle').inner_text() == 'Pedido #150'
            assert page.locator('#orderDialog [id^="pedido-"]').count() == 1
            close_order()
            page.fill('#orderSearch', '')
            # Exportação usa os 150, mesmo em lista/fila filtrada.
            for format in ('csv', 'pdf'):
                with page.expect_request(lambda req: req.url.endswith('/reports/' + format) and req.method == 'POST') as sent:
                    with page.expect_download() as download_info:
                        page.click(f'[data-export="{format}"]')
                assert len(sent.value.post_data_json['resultados']) == 150
                content = Path(download_info.value.path()).read_bytes()
                assert content.startswith(b'%PDF-') if format == 'pdf' else content.startswith(b'\xef\xbb\xbf')
                if output:
                    (output / f'relatorio-real.{format}').write_bytes(content)
            assert '150 pedido(s)' in page.locator('#exportStatus').inner_text()
            # Falha de exportação visível, botões reativados para tentar novamente.
            page.route('**/reports/pdf', lambda route: route.fulfill(status=503, content_type='application/json', body='{"detail":"Serviço temporariamente indisponível."}'))
            page.click('[data-export="pdf"]')
            page.wait_for_function("document.getElementById('exportStatus').classList.contains('state-error')")
            assert page.locator('[data-export="pdf"]').is_enabled()
            page.unroute('**/reports/pdf')
            # Metodologia em painéis com estado real e glossário disponível.
            page.goto(url + '/como-funciona.html')
            page.wait_for_function("document.querySelector('#methodModelStatus').textContent.includes('API conectada')")
            assert '4 de 4' in page.locator('#methodModelStatus').inner_text()
            panel('methodModels')
            assert page.locator('[data-threshold]').count() == 4
            assert page.locator('[data-threshold="xgboost"]').inner_text() == '76,0%'
            page.locator('.topbar [data-glossary]').click()
            for term, expected in [('XGBoost', 'Extreme Gradient Boosting'), ('MLP', 'Multilayer Perceptron'), ('FP', 'Falso positivo'), ('API', 'Application Programming Interface')]:
                page.fill('#glossarySearch', term)
                assert expected in page.locator('#glossaryList').inner_text()
            shot('glossario')
            page.keyboard.press('Escape')
            # Pedido individual real: quatro painéis e seleção de fatores por modelo.
            raw = batch['resultados'][0]['input']
            item = client.post(url + '/predict', json=raw).json()
            page.evaluate("data => sessionStorage.setItem('predictionResult', JSON.stringify(data))", item)
            page.goto(url + '/resultado.html')
            assert page.locator('#diagnosis').is_visible()
            assert page.locator('#modelsChart .model-row').count() == 4
            assert page.locator('#factorsChart .model-factors-card').count() == 4
            shot('individual')
            panel('explanations')
            assert page.locator('#singleFactors .model-factors-card:visible').count() == 1
            page.select_option('#singleFactors-select', '0')
            assert 'Árvore' in page.locator('#singleFactors .model-factors-card:visible').inner_text()
            assert page.locator('#tab-individualProfiles').count() == 0
            with page.expect_download() as info:
                page.click('[data-export="pdf"]')
            assert Path(info.value.path()).read_bytes().startswith(b'%PDF-')
            # Mobile: navegação, gráficos e diálogos sem overflow global.
            page.set_viewport_size({'width': 390, 'height': 844})
            no_overflow()
            page.goto(url + '/resultado-lote.html')
            for name in ['overview', 'comparison', 'priority', 'disagreements', 'orders']:
                panel(name)
                no_overflow()
            panel('overview')
            shot('mobile-visao-geral')
            panel('priority')
            page.locator('#priorityRows [data-open-order]').first.click()
            no_overflow()
            shot('mobile-pedido')
            page.click('#order-tab-models')
            assert page.locator('#order-view-models').evaluate('(e)=>e.scrollWidth<=e.clientWidth+1')
            page.click('#order-tab-factors')
            assert page.locator('#order-view-factors').evaluate('(e)=>e.scrollWidth<=e.clientWidth+1')
            close_order()
            page.goto(url + '/como-funciona.html')
            no_overflow()
            # Formulário por etapas: validação revela campo inválido e não perde dados.
            page.goto(url)
            assert not page.locator('#appModeSwitch').count()
            fields = {'purchaseDate':'2018-07-01','purchaseTime':'10:00','price':'349.90',
                      'freightValue':'47.50','carrierDatetime':'2018-07-02T10:00',
                      'estimatedDeliveryDatetime':'2018-07-12T18:00','weight':'2350',
                      'height':'18','width':'32','length':'41','distance':'612.4',
                      'customerCity':'santo andre','sellerCity':'sao paulo','categoryName':'health_beauty'}
            page.evaluate("fields => Object.entries(fields).forEach(([id,val])=>{const e=document.getElementById(id);e.value=val;e.dispatchEvent(new Event('input', {bubbles:true}));})", fields)
            assert page.locator('#form-step-0').is_visible()
            original = page.locator('#price').input_value()
            page.locator('#price').press('Enter')
            assert page.locator('#form-step-1').is_visible()
            page.click('#formPrev')
            assert page.locator('#price').input_value() == original
            page.fill('#purchaseDate', '')
            page.click('#formNext')
            assert page.locator('#form-step-0').is_visible()
            assert page.locator('#purchaseDate').evaluate('(e)=>e===document.activeElement')
            page.fill('#purchaseDate', fields['purchaseDate'])
            for _ in range(3):
                page.click('#formNext')
            assert page.locator('#form-step-3').is_visible()
            no_overflow()
            shot('mobile-formulario')
            page.route('**/predict', lambda route: route.fulfill(status=503, content_type='application/json', body='{"detail":"Modelo indisponível. Tente novamente."}'))
            page.locator('#predictionForm button[type="submit"]').click()
            page.wait_for_selector('#formStatus')
            assert 'Modelo indisponível' in page.locator('#formStatus').inner_text()
            assert page.locator('#loadingOverlay').get_attribute('class').endswith('hidden')
            assert not page.locator('main').evaluate('(e)=>e.inert')
            page.unroute('**/predict')
            page.locator('#predictionForm button[type="submit"]').click()
            try:
                page.wait_for_url('**/resultado.html', timeout=30000)
            except Exception:
                print('Erro na nova tentativa:', page.locator('#formStatus').inner_text(), 'JS:', errors, 'estado:', page.evaluate('[isSubmitting, document.activeElement?.id]'))
                shot('erro-formulario')
                raise
            assert not page.evaluate("JSON.parse(sessionStorage.getItem('predictionResult')).demo_mode")
            # Avaliação sem rótulos também utiliza a API.
            page.goto(url)
            page.click('#simulationMode')
            stream=io.StringIO(newline='')
            writer=csv.DictWriter(stream,fieldnames=[h for h in headers if h!='target_real_atraso'],extrasaction='ignore')
            writer.writeheader()
            writer.writerows(seed[:7])
            page.set_input_files('#csvFile',{'name':'sem-rotulos.csv','mimeType':'text/csv','buffer':stream.getvalue().encode()})
            page.route('**/predict-batch',lambda route:route.abort('connectionrefused'))
            page.click('#batchSubmitButton')
            page.wait_for_selector('#csvStatus.csv-error')
            assert page.evaluate("sessionStorage.getItem('batchPredictionResult')") is None
            page.unroute('**/predict-batch')
            page.click('#batchSubmitButton')
            page.wait_for_url('**/resultado-lote.html')
            panel('comparison')
            assert 'Sem resultado real' in page.locator('#evaluationNotice').inner_text()
            assert page.locator('.matrix-cell:not(:disabled)').count() == 0
            scores = page.locator('#comparisonTable .metric-emphasis').all_text_contents()
            assert scores == ['—'] * 4, scores
            with page.expect_download() as info:
                page.click('[data-export="pdf"]')
            assert Path(info.value.path()).read_bytes().startswith(b'%PDF-')
            # Compatibilidade de links antigos, estados incompletos e entrada sem análise.
            page.goto(url + '/resultado-lote.html#scatter')
            assert page.locator('#overview').is_visible()
            page.evaluate('sessionStorage.clear()')
            page.goto(url + '/resultado-lote.html')
            page.wait_for_url(url + '/index.html')
            page.goto(url + '/resultado.html')
            page.wait_for_url(url + '/index.html')
            assert not errors, errors
            browser.close()
            print('Frontend OK: contagens de 1, 7, 100, 150 e 203 pedidos e rejeição de 150 resultados para upload de 100, modelos treinados, CSV exportado, resumos antigos, painéis, filtros, teclado e mobile.')
finally:
    server.terminate()
    server.wait(timeout=10)
