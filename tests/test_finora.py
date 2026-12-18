"""Browser regression checks for the actual deployed HTML, with temporary data only."""
import json, os, threading, unittest, tempfile
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
EVIDENCE=os.getenv('FINORA_EVIDENCE')
class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

class FinoraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=str(ROOT)))
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
        cls.url=f'http://127.0.0.1:{cls.server.server_port}/index.html'
        cls.pw=sync_playwright().start()
        opts={'headless':True}
        if os.getenv('CHROMIUM_PATH'): opts['executable_path']=os.environ['CHROMIUM_PATH']
        cls.browser=cls.pw.chromium.launch(**opts)
    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.pw.stop(); cls.server.shutdown(); cls.server.server_close()
    def setUp(self):
        self.ctx=self.browser.new_context(viewport={'width':1366,'height':900},accept_downloads=True)
        self.p=self.ctx.new_page(); self.errors=[]; self.p.on('pageerror',lambda e:self.errors.append(str(e)))
        self.p.goto(self.url)
    def tearDown(self):
        self.ctx.close(); self.assertEqual(self.errors,[])
    def click(self,s): self.p.locator(s).click()
    def fill(self,s,v): self.p.locator(s).fill(str(v))
    def state(self): return self.p.evaluate("JSON.parse(localStorage.getItem('finora.v3'))")
    def section(self,name):
        self.p.locator(f'button.nav[data-page="{name}"]:visible').click(); expect(self.p.locator('#'+name)).to_be_visible()
    def enter(self,demo=False):
        self.click('.landing-enter'); expect(self.p.locator('#modal')).to_have_class('modal open'); self.click('#welcomeDemo' if demo else '#welcomeEmpty'); expect(self.p.locator('#overview')).to_be_visible()
    def shot(self,name):
        if EVIDENCE: self.p.screenshot(path=str(Path(EVIDENCE)/f'{name}.png'),animations='disabled')
    def tx(self,kind,cat,amount,note='Проверка',date=None):
        self.click('#addBtn'); self.p.locator('#txType').select_option(kind); self.p.locator('#txCat').select_option(label=cat); self.fill('#txAmount',amount); self.fill('#txNote',note)
        if date: self.fill('#txDate',date)
        self.click('#txForm button'); expect(self.p.locator('#modal')).not_to_have_class('modal open')
    def test_01_first_entry_empty_and_reload(self):
        self.shot('landing'); self.click('.landing-enter'); self.shot('welcome'); self.click('#welcomeEmpty'); self.assertEqual(self.state()['transactions'],[]); self.assertIn('0',self.p.locator('#balance').inner_text()); self.p.reload(); expect(self.p.locator('#overview')).to_be_visible(); expect(self.p.locator('#modal')).not_to_have_class('modal open')
    def test_02_demo_and_reset(self):
        self.enter(True); s=self.state(); self.assertEqual((len(s['transactions']),len(s['budgets']),len(s['goals'])),(60,5,3)); self.assertTrue(s['demo']); self.shot('dashboard'); self.click('#startPersonal'); self.click('#confirmAction'); self.assertFalse(self.state()['demo']); self.assertEqual(self.state()['transactions'],[])
    def test_03_navigation_history(self):
        self.enter();
        for name in ['transactions','budgets','goals','calculator','settings','overview']: self.section(name); self.assertTrue(self.p.url.endswith('#'+name))
        self.p.go_back(); expect(self.p.locator('#settings')).to_be_visible(); self.p.go_forward(); expect(self.p.locator('#overview')).to_be_visible(); self.click('#backHome'); expect(self.p.locator('#landing')).to_be_visible()
    def test_04_transactions_crud_balance(self):
        self.enter(); self.tx('income','Зарплата',10000,'Доход'); self.tx('expense','Продукты',2500,'Покупки'); self.assertEqual(self.p.locator('#balance').inner_text(),self.p.evaluate('money(7500)')); self.section('transactions'); expect(self.p.locator('#transactionTable')).to_contain_text('Покупки'); self.p.locator('tr',has_text='Покупки').locator('[data-edit]').click(); self.fill('#txAmount','3000'); self.click('#txForm button'); self.assertEqual(sum(t['amount']*(1 if t['type']=='income' else -1) for t in self.state()['transactions']),7000); self.p.locator('tr',has_text='Покупки').locator('[data-delete]').click(); self.click('#cancelAction'); self.assertEqual(len(self.state()['transactions']),2); self.p.locator('tr',has_text='Покупки').locator('[data-delete]').click(); self.click('#confirmAction'); self.assertEqual(len(self.state()['transactions']),1); self.section('overview'); self.assertEqual(self.p.locator('#balance').inner_text(),self.p.evaluate('money(10000)'))
    def test_05_filters_and_period(self):
        self.enter(); self.tx('income','Зарплата',100,'Премия','2025-01-15'); self.tx('expense','Продукты',20,'Хлеб','2025-02-01'); self.section('transactions'); self.p.locator('#filterType').select_option('expense'); expect(self.p.locator('#transactionTable')).to_contain_text('Хлеб'); expect(self.p.locator('#transactionTable')).not_to_contain_text('Премия'); self.p.locator('#filterMonth').select_option('2025-01'); expect(self.p.locator('#transactionTable')).to_contain_text('Найдено: 0'); self.p.locator('#filterType').select_option('all'); self.fill('#search','Прем'); expect(self.p.locator('#transactionTable')).to_contain_text('Премия')
    def test_06_budget_limit(self):
        self.enter(); self.tx('expense','Продукты',1200); self.section('budgets'); self.p.locator('#budgetCat').select_option(label='Продукты'); self.fill('#budgetAmount',1000); self.click('#budgetForm button'); expect(self.p.locator('#budgetList')).to_contain_text('Превышение'); expect(self.p.locator('#budgetList')).to_contain_text('200'); self.click('[data-remove-budget]'); self.click('#confirmAction'); self.assertEqual(self.state()['budgets'],{}); self.assertEqual(len(self.state()['transactions']),1)
    def test_07_goals_and_limits(self):
        self.enter(); self.section('goals'); self.click('#newGoal'); self.fill('#goalName','Поездка'); self.fill('#goalTarget',5000); self.fill('#goalSaved',1000); self.click('#goalForm button'); self.click('[data-fund]'); self.fill('#fundAmount',5000); self.click('#fundForm button'); self.assertEqual(self.state()['goals'][0]['saved'],1000); self.fill('#fundAmount',4000); self.click('#fundForm button'); self.assertEqual(self.state()['goals'][0]['saved'],5000); expect(self.p.locator('[data-fund]')).to_be_disabled(); self.assertEqual(self.state()['transactions'],[]); self.click('[data-delete-goal]'); self.click('#confirmAction'); self.assertEqual(self.state()['goals'],[])
    def test_08_invalid_forms(self):
        self.enter(); self.click('#addBtn'); self.fill('#txAmount','-1'); self.click('#txForm button'); self.assertEqual(self.state()['transactions'],[]); expect(self.p.locator('#txAmount')).to_be_visible(); self.p.keyboard.press('Escape'); expect(self.p.locator('#modal')).not_to_have_class('modal open')
    def test_09_loan_calculations(self):
        self.enter(); self.section('calculator'); self.fill('#principal',120000); self.fill('#rate',0); self.fill('#term',12); result=self.p.evaluate('loan(120000,0,12)'); self.assertEqual((result['payment'],result['over'],result['total']),(10000,0,120000)); expect(self.p.locator('#schedule tbody tr')).to_have_count(12); self.fill('#rate',12); result=self.p.evaluate('loan(120000,12,12)'); self.assertEqual(result['rows'][-1]['balance'],0); self.assertAlmostEqual(sum(x['principal'] for x in result['rows']),120000,places=2); self.assertAlmostEqual(sum(x['payment'] for x in result['rows']),result['total'],places=2); self.shot('calculator'); self.fill('#term',0); expect(self.p.locator('#loanResult')).to_contain_text('корректную'); expect(self.p.locator('#schedule tbody tr')).to_have_count(0)
    def test_10_savings(self):
        self.enter(); self.section('calculator'); self.fill('#savingStart',20000); self.fill('#savingMonthly',5000); self.fill('#savingTerm',12); expect(self.p.locator('#savingResult')).to_contain_text('80'); self.fill('#savingTerm',0); expect(self.p.locator('#savingResult')).to_contain_text('корректные')
    def test_11_backup_import_export(self):
        self.enter(); self.tx('income','Зарплата',2000,'=1+1'); self.section('settings');
        with self.p.expect_download() as dl: self.click('#backup')
        backup=Path(dl.value.path()).read_bytes(); self.assertEqual(json.loads(backup)['transactions'][0]['amount'],2000)
        with self.p.expect_download() as dl: self.click('#exportSettings')
        csv=Path(dl.value.path()).read_text(encoding='utf-8-sig'); self.assertIn("'=1+1",csv)
        self.click('#clearAll'); self.click('#confirmAction'); self.assertEqual(self.state()['transactions'],[])
        self.p.locator('#importFile').set_input_files({'name':'test.json','mimeType':'application/json','buffer':backup}); self.click('#confirmAction'); self.assertEqual(self.state()['transactions'][0]['amount'],2000)
    def test_12_invalid_backup(self):
        self.enter(); self.tx('income','Зарплата',1000); self.section('settings'); self.p.locator('#importFile').set_input_files({'name':'bad.json','mimeType':'application/json','buffer':b'{"version":1,"transactions":[]}' }); expect(self.p.locator('#toast')).to_contain_text('Некорректный'); self.assertEqual(len(self.state()['transactions']),1)
    def test_13_mobile_routes(self):
        self.p.set_viewport_size({'width':390,'height':844}); self.enter(True); self.shot('mobile');
        for name in ['transactions','budgets','goals','calculator','settings','overview']:
            self.section(name); self.assertLessEqual(self.p.evaluate('document.documentElement.scrollWidth'),391)
        self.click('#mobileHome'); expect(self.p.locator('#landing')).to_be_visible()
    def test_14_input_xss(self):
        self.enter(); self.tx('expense','Продукты',100,'<img src=x onerror=alert(1)>'); self.section('transactions'); expect(self.p.locator('#transactionTable')).to_contain_text('<img src=x onerror=alert(1)>'); self.assertEqual(self.p.locator('#transactionTable img').count(),0)
    def test_15_tablet_routes(self):
        self.p.set_viewport_size({'width':820,'height':1180}); self.enter(); self.section('settings'); self.section('overview'); self.assertLessEqual(self.p.evaluate('document.documentElement.scrollWidth'),821)
if __name__=='__main__': unittest.main(verbosity=2)
