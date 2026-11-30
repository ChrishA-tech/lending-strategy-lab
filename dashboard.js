const el = id => document.getElementById(id);
const pct = x => (100 * x).toFixed(1) + '%';
const euro = new Intl.NumberFormat('en-IE', {style:'currency', currency:'EUR', maximumFractionDigits:0});
const money = x => euro.format(x);
const vintage = el('vintage');
const band = el('band');
const rateText = rate => rate === null ? 'Above 100%' : pct(rate);

function table(target, headers, rows) {
  const element = document.createElement('table');
  for (const [index, row] of [headers, ...rows].entries()) {
    const tr = element.insertRow();
    for (const value of row) {
      const cell = document.createElement(index === 0 ? 'th' : 'td');
      if (index === 0) cell.scope = 'col';
      cell.textContent = value;
      tr.append(cell);
    }
  }
  el(target).replaceChildren(element);
}

function forecast() {
  const row = BENCHMARK.vintages.find(item => item.quarter === vintage.value);
  const svg = el('curve');
  svg.replaceChildren();
  const maximum = Math.ceil(Math.max(row.actual[11], row.predicted[11], row.baseline[11]) * 20) / 20;
  const add = (tag, attrs, text) => {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    if (text) node.textContent = text;
    svg.append(node);
  };
  const x = i => 58 + i * 53;
  const y = n => 220 - 195 * n / (maximum || 1);
  for (let i = 0; i <= 4; i++) {
    const value = maximum * i / 4;
    add('line', {x1:58,x2:694,y1:y(value),y2:y(value)});
    add('text', {x:50,y:y(value)+4,'text-anchor':'end'}, pct(value));
  }
  for (const month of [0,3,6,9,12]) {
    add('text', {x:x(month),y:243,'text-anchor':'middle'}, String(month));
  }
  add('text',{x:376,y:263,'text-anchor':'middle'},'Months since origination');
  for (const [key, colour] of [['actual','--mint'],['predicted','--blue'],['baseline','--gold']]) {
    const points = [0,...row[key]].map((value,index) => x(index)+','+y(value)).join(' ');
    add('polyline',{points,stroke:'var('+colour+')',fill:'none','stroke-width':3});
  }
  el('curve-summary').textContent = row.count.toLocaleString() + ' loans. Twelve-month default: ' +
    pct(row.actual[11]) + ' observed, ' + pct(row.predicted[11]) + ' logistic, ' + pct(row.baseline[11]) + ' rating baseline.';
}

function analysis() {
  const stress = Number(el('stress').value), funding = Number(el('funding').value)/100, lgd = Number(el('lgd').value)/100;
  const cap = el('cap').valueAsNumber, market = el('market').valueAsNumber / 100;
  el('stress-value').textContent = stress.toFixed(1) + '×';
  el('funding-value').textContent = pct(funding);
  el('lgd-value').textContent = pct(lgd);
  if (!el('cap').validity.valid || !el('market').validity.valid || !Number.isFinite(cap) || !Number.isFinite(market)) {
    el('decision').textContent = 'Enter a valid payment cap and market rate.';
    for (const id of ['cards','sensitivity','policy','portfolio']) el(id).replaceChildren();
    return;
  }
  const price = record => ({amount:record.amount, months:record.term, rate:Math.min(record.rate,market),
    pd:Math.min(1,record.pd * stress), lgd, funding, cost:40, recoveryMonths:6});
  const record = BENCHMARK.bands.find(item => item.rating === band.value);
  const terms = price(record);
  const result = Finance.economics(terms);
  const offer = Finance.choose(terms,cap);
  const minimum = Finance.breakEven(terms);
  el('decision').textContent = offer ? 'Illustrative offer: ' + money(offer.amount) + ' at ' + pct(terms.rate) +
    '. Expected NPV ' + money(offer.npv) + ' after applying the monthly payment cap.' :
    'No candidate amount meets both the non-negative NPV and payment-cap rules at ' + pct(terms.rate) + '.';
  const items = [['Forecast 12-month PD',pct(terms.pd)],['Full-amount expected NPV',money(result.npv)],
                 ['Full-amount expected principal loss',money(result.loss)],['Break-even rate',rateText(minimum)]];
  el('cards').replaceChildren(...items.map(([label,value]) => {
    const card=document.createElement('article'), text=document.createElement('span'), number=document.createElement('strong');
    text.textContent=label; number.textContent=value; card.append(text,number); return card;
  }));
  const shifts = [0,.02,.04];
  table('sensitivity',['Default-risk multiplier',...shifts.map(shift=>pct(funding+shift)+' funding')],
    [.75,1,1.5,2].map(scale => [scale.toFixed(2)+'× selected',...shifts.map(shift=>
      money(Finance.economics({...terms,pd:Math.min(1,terms.pd*scale),funding:funding+shift}).npv))]));
  const rows = BENCHMARK.bands.map(item => {
    const assumptions = price(item);
    const scenario = Finance.choose(assumptions,cap);
    const cutoff = ['AA','A','B','C'].includes(item.rating)
      ? {amount:item.amount,...Finance.economics({...assumptions,rate:item.rate})} : null;
    return {item, assumptions, scenario, cutoff};
  });
  table('policy',['Band','Observed 12m default','Model 12m default','Historical median rate','Break-even rate','Rating cutoff','Scenario offer'],
    rows.map(({item,assumptions,scenario,cutoff}) =>
      [item.rating,pct(item.observed),pct(item.pd),pct(item.rate),rateText(Finance.breakEven(assumptions)),
        cutoff ? 'Accept' : 'Decline',scenario ? money(scenario.amount) : 'Decline']));
  const summaries = [['Rating cutoff','cutoff'],['NPV and payment cap','scenario']].map(([label,key]) => {
    const totals = {count:0, amount:0, npv:0, loss:0};
    for (const row of rows) {
      const offer = row[key];
      if (!offer) continue;
      totals.count += row.item.count;
      for (const field of ['amount','npv','loss']) totals[field] += offer[field] * row.item.count;
    }
    return [label,pct(totals.count/BENCHMARK.test),totals.count ? money(totals.amount/totals.count) : '—',
      money(totals.npv),money(totals.loss)];
  });
  table('portfolio',['Method','Illustrative approval share','Mean offer','Expected total NPV','Expected principal loss'],summaries);
}

if (typeof BENCHMARK === 'undefined') {
  el('overview').textContent = 'Benchmark snapshot unavailable. Rebuild it with build.py.';
  el('controls').hidden = true;
} else {
  el('overview').textContent = BENCHMARK.train.toLocaleString() + ' training loans · ' +
    BENCHMARK.test.toLocaleString() + ' time-held-out loans · recorded defaults within 12 months.';
  vintage.append(...BENCHMARK.vintages.map(r=>new Option(r.quarter)));
  band.append(...BENCHMARK.bands.map(r=>new Option(r.rating)));
  band.value = 'C';
  table('benchmark',['Method','Brier ↓','ROC AUC ↑','Average precision ↑'],
    Object.entries(BENCHMARK.metrics).map(([label,m])=>[label,m.brier.toFixed(4),m.rocAuc.toFixed(4),m.prAuc.toFixed(4)]));
  vintage.addEventListener('change',forecast);
  el('controls').addEventListener('input',analysis);
  forecast();
  analysis();
}
