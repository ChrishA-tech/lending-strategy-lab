/* Expected cash flows for a fixed-rate, amortising loan. */
const Finance = (() => {
  function payment(amount, annualRate, months) {
    const rate = annualRate / 12;
    return rate === 0 ? amount / months : amount * rate / -Math.expm1(-months * Math.log1p(rate));
  }

  function economics({amount, months, rate, pd, lgd, funding, cost, recoveryMonths}) {
    if (![amount, months, rate, pd, lgd, funding, cost, recoveryMonths].every(Number.isFinite) ||
        amount <= 0 || !Number.isInteger(months) || months < 1 ||
        rate < 0 || funding < 0 || cost < 0 || recoveryMonths < 0 ||
        pd < 0 || pd > 1 || lgd < 0 || lgd > 1) {
      throw new RangeError('Invalid lending assumptions');
    }
    const hazard = 1 - Math.pow(1 - pd, 1 / 12);
    const instalment = payment(amount, rate, months);
    const discount = Math.pow(1 + funding, 1 / 12);
    let balance = amount, survival = 1, npv = -amount - cost, loss = 0;
    for (let month = 1; month <= months; month++) {
      const defaultMass = survival * hazard;
      survival -= defaultMass;
      const discounted = Math.pow(discount, month);
      npv += survival * instalment / discounted;
      npv += defaultMass * balance * (1 - lgd) / (discounted * Math.pow(discount, recoveryMonths));
      loss += defaultMass * balance * lgd / discounted;
      balance = Math.max(0, balance * (1 + rate / 12) - instalment);
    }
    return {npv, loss, payment: instalment};
  }

  function breakEven(assumptions, ceiling = 1) {
    if (economics({...assumptions, rate: 0}).npv >= 0) return 0;
    if (economics({...assumptions, rate: ceiling}).npv < 0) return null;
    let low = 0, high = ceiling;
    for (let i = 0; i < 40; i++) {
      const rate = (low + high) / 2;
      if (economics({...assumptions, rate}).npv >= 0) high = rate;
      else low = rate;
    }
    return high;
  }

  function choose(assumptions, paymentCap) {
    for (const fraction of [1, 0.75, 0.5]) {
      const amount = assumptions.amount * fraction;
      const result = economics({...assumptions, amount});
      if (result.npv >= 0 && result.payment <= paymentCap) return {amount, ...result};
    }
    return null;
  }

  return {payment, economics, breakEven, choose};
})();
if (typeof module !== 'undefined') module.exports = Finance;
