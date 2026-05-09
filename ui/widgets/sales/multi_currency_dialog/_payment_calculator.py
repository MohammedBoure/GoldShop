# ui/widgets/sales/_payment_calculator.py
"""
وحدة مسؤولة حصراً عن حسابات الدفع متعدد العملات.
لا تحتوي على أي عنصر واجهة Qt — قابلة للاختبار منفردة.
"""

from dataclasses import dataclass, field
from typing import List, Dict


@dataclass
class PaymentState:
    """نتيجة حساب `PaymentCalculator.compute()`."""
    total_collected: float = 0.0
    total_paid_dzd: float = 0.0
    wallet_used: float = 0.0
    remaining: float = 0.0
    remaining_grams: float = 0.0
    is_fully_paid: bool = False
    has_change: bool = False
    change_amount: float = 0.0
    payments: Dict = field(default_factory=dict)


class PaymentCalculator:
    """
    يحسب حالة الدفع بناءً على قيم العملات والمحفظة.

    الاستخدام:
        calc = PaymentCalculator(net_to_pay, total_weight, tolerance=10.0)
        state = calc.compute(currency_rows, wallet_used)
    """

    def __init__(self, net_to_pay: float, total_weight: float, tolerance: float = 10.0):
        self.net_to_pay = round(float(net_to_pay), 2)
        self.total_weight = float(total_weight)
        self.tolerance = float(tolerance)
        self.gold_rate = (self.net_to_pay / self.total_weight) if self.total_weight > 0 else 1.0

    def compute(self, currency_rows: List[Dict], wallet_used: float = 0.0) -> PaymentState:
        """
        currency_rows: liste de {'currency_id', 'code', 'amount', 'rate'}
        wallet_used: montant déduit du solde client
        """
        state = PaymentState(wallet_used=wallet_used)
        state.total_collected = wallet_used
        state.payments = {}

        for row in currency_rows:
            amount = float(row.get('amount', 0))
            rate   = float(row.get('rate', 1))
            if amount <= 0:
                continue

            equiv = amount * rate
            state.total_paid_dzd  += equiv
            state.total_collected += equiv
            state.payments[row['currency_id']] = {
                'amount': amount,
                'rate':   rate,
                'code':   row['code'],
            }

        state.remaining = self.net_to_pay - state.total_collected

        if state.remaining > self.tolerance:
            state.is_fully_paid  = False
            state.has_change     = False
            if self.total_weight > 0:
                state.remaining_grams = state.remaining / self.gold_rate
        elif state.remaining < -self.tolerance:
            state.is_fully_paid = True
            state.has_change    = True
            state.change_amount = abs(state.remaining)
        else:
            state.is_fully_paid = True
            state.has_change    = False

        return state

    def solder(self, row_index: int, currency_rows: List[Dict], wallet_used: float = 0.0) -> float:
        """
        يحسب المبلغ المطلوب لتصفية الباقي بعملة صف معين.
        يُعيد القيمة المُقترحة للـ SpinBox.
        """
        paid_others = wallet_used
        for i, row in enumerate(currency_rows):
            if i == row_index:
                continue
            amount = float(row.get('amount', 0))
            rate   = float(row.get('rate', 1))
            paid_others += amount * rate

        remaining_dzd = self.net_to_pay - paid_others
        if remaining_dzd <= 0.01:
            return 0.0

        current_rate = float(currency_rows[row_index].get('rate', 1))
        if current_rate <= 0:
            return 0.0

        val = round(remaining_dzd / current_rate, 3)
        return max(0.0, val)

    def extra_discount_for_force_paid(self, total_paid_dzd: float, wallet_used: float) -> float:
        """
        يحسب الخصم الإضافي عند استخدام 'Liquider sans Dette'.
        """
        remaining = self.net_to_pay - (total_paid_dzd + wallet_used)
        if 0 < remaining:
            return remaining
        return 0.0
