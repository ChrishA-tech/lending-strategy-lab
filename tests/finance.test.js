const assert = require('node:assert/strict');
const {test} = require('node:test');
const {payment,economics,breakEven,choose} = require('../finance');
const base={amount:1200,months:12,rate:.20,pd:0,lgd:.65,funding:.06,cost:40,recoveryMonths:6};

test('zero-rate schedule pays off principal exactly', () => {
  assert.equal(payment(1200,0,12),100);
  const r=economics({...base,rate:0,funding:0,cost:0});
  assert.equal(r.npv,0);
  assert.equal(r.loss,0);
});
test('default, recovery and funding change NPV in the expected direction', () => {
  const loss=economics({...base,pd:.2});
  assert.ok(loss.npv<economics(base).npv && loss.loss>0);
  assert.ok(economics({...base,pd:.2,lgd:.8}).npv<loss.npv);
  assert.ok(economics({...base,pd:.2,funding:.1}).npv<loss.npv);
  assert.ok(economics({...base,pd:.2,recoveryMonths:12}).npv<loss.npv);
});
test('break-even rate solves NPV and handles an infeasible ceiling', () => {
  const r=breakEven(base);
  assert.ok(r>0 && Math.abs(economics({...base,rate:r}).npv)<1e-6);
  assert.equal(breakEven({...base,pd:1,lgd:1}),null);
});
test('failing payment cap results in smaller offers or a decline', () => {
  assert.equal(choose(base,110).amount,900);
  assert.equal(choose(base,0),null);
});
test('invalid inputs are rejected', () => {
  assert.throws(()=>economics({...base,pd:1.1}),RangeError);
  assert.throws(()=>economics({...base,rate:NaN}),RangeError);
});
