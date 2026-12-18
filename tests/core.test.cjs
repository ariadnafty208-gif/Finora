const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {test} = require('node:test');
const assert = require('node:assert/strict');
const html = fs.readFileSync(path.join(__dirname, '../index.html'), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const core = script.match(/\/\/ FINORA_CORE_START\n([\s\S]*?)\/\/ FINORA_CORE_END/)[1];
const context = vm.createContext({});
// Executes the same core source that the HTML uses. No DOM mocking and no duplicated implementation.
const run = code => JSON.parse(JSON.stringify(vm.runInContext(code,context)));
vm.runInContext(core,context);
const scenarios = [
 ['Empty state is valid', 'validate(empty())', true],
 ['Empty totals','totals([])',{income:0,expense:0,net:0}],
 ['Income 10000 and expense 2500','totals([{type:"income",amount:10000},{type:"expense",amount:2500}])',{income:10000,expense:2500,net:7500}],
 ['Negative balance','totals([{type:"expense",amount:500}])',{income:0,expense:500,net:-500}],
 ['Exact cent sum','totals([{type:"income",amount:0.1},{type:"income",amount:0.2}])',{income:0.3,expense:0,net:0.3}],
 ['Large sum across 10000 records','totals(Array.from({length:10000},()=>({type:"income",amount:999999999.99})))',{income:9999999999900,expense:0,net:9999999999900}],
 ['Category sum in cents','sumMoney(Array.from({length:10000},()=>({amount:999999999.99})))',9999999999900],
 ['Demo schema valid','validate(demo())',true],
 ['Demo contains 60 entries','demo().transactions.length',60],
 ['Demo has 5 budgets','Object.keys(demo().budgets).length',5],
 ['Demo has 3 goals','demo().goals.length',3],
 ['Leap day valid','validDate("2024-02-29")',true],
 ['Invalid leap day','validDate("2025-02-29")',false],
 ['Impossible day rejected','validDate("2026-04-31")',false],
 ['Wrong format rejected','validDate("18.12.2026")',false],
 ['Schema version rejected','validate({...empty(),version:2})',false],
 ['Incomplete backup rejected','validate({version:1,demo:false,transactions:[]})',false],
 ['Negative budget rejected','validate({...empty(),budgets:{"Продукты":-5}})',false],
 ['Impossible goal rejected','validate({...empty(),goals:[{id:"1",name:"Тест",target:100,saved:101}]})',false],
 ['Duplicate operation IDs rejected','(()=>{let s=demo();s.transactions.push(s.transactions[0]);return validate(s)})()',false],
 ['Invalid amount rejected','(()=>{let s=demo();s.transactions[0].amount=-10;return validate(s)})()',false],
 ['Sub-cent operation rejected','(()=>{let s=demo();s.transactions[0].amount=1.001;return validate(s)})()',false],
 ['Unknown category rejected','(()=>{let s=demo();s.transactions[0].category="???";return validate(s)})()',false],
 ['Cash forecast 20000 plus 5000 times 12','savingForecast(20000,5000,12)',{total:80000,addition:60000}],
 ['Cash forecast cent precision','savingForecast(0.01,0.07,3)',{total:0.22,addition:0.21}],
 ['CSV formula is neutralized','csvCell("=1+1")','"\'=1+1"'],
 ['CSV quote escaping','csvCell(\'a"b\')','"a""b"'],
 ['HTML escaping','esc("<img>")','&lt;img&gt;'],
 ['Zero rate payment','loan(120000,0,12).payment',10000],
 ['Zero rate total','loan(120000,0,12).total',120000],
 ['Zero rate overpayment','loan(120000,0,12).over',0],
 ['Positive rate payment','loan(120000,12,12).payment',10661.85],
 ['Positive rate final balance','loan(120000,12,12).rows.at(-1).balance',0],
 ['All principal returned','Math.round(loan(120000,12,12).rows.reduce((s,r)=>s+r.principal,0)*100)/100',120000],
 ['Schedule total matches total','(()=>{let l=loan(120000,12,12);return Math.round(l.rows.reduce((s,r)=>s+r.payment,0)*100)/100===l.total})()',true],
 ['Schedule payment = principal + interest','loan(120000,12,12).rows.every(r=>Math.round(r.payment*100)===Math.round(r.principal*100)+Math.round(r.interest*100))',true],
 ['Maximum loan term has 360 lines','loan(1000000,25,360).rows.length',360],
 ['Single-month loan ends at zero','loan(12345.67,17,1).rows[0].balance',0]
];
for(const [name,code,expected] of scenarios) test(name,()=>assert.deepEqual(run(code),expected));
test('Application script syntax parses',()=>assert.doesNotThrow(()=>new vm.Script(script)));
test('Static sections and IDs are unique',()=>{
 const markup=html.split('<script>')[0]; const ids=[...markup.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
 assert.equal(new Set(ids).size,ids.length); for(const id of ['landing','overview','transactions','budgets','goals','calculator','settings','modal']) assert.ok(ids.includes(id));
});
