# Touch Design System

هذه الوثيقة تنفذ أساس `TUX-01`: قواعد تصميم موحدة لشاشة اللمس كي لا
يتم إصلاح كل حوار بطريقة مختلفة. القواعد موجودة في:

```text
ui/touch_design.py
```

## القيم الأساسية

| الثابت | القيمة | الاستخدام |
| --- | ---: | --- |
| `TOUCH_BUTTON_HEIGHT` | `48` | أقل ارتفاع لأزرار الضغط الرئيسية |
| `TOUCH_INPUT_HEIGHT` | `46` | أقل ارتفاع للحقول النصية والرقمية |
| `TOUCH_TABLE_ROW_HEIGHT` | `42` | ارتفاع صفوف الجداول والقوائم |
| `TOUCH_TABLE_HEADER_HEIGHT` | `40` | ارتفاع رؤوس الجداول |
| `TOUCH_DIALOG_MARGIN` | `16` | هامش الحوارات الكبيرة |
| `TOUCH_DIALOG_SPACING` | `12` | المسافة بين عناصر الحوارات |
| `TOUCH_FONT_SIZE` | `14` | حجم خط عملي للمدخلات والأزرار |

هذه القيم محافظة: أكبر من الوضع المكتبي القديم، لكنها لا تجعل كل البرنامج
ضخما. في الحوارات المهمة مثل البيع والدفع والموردين يمكن استعمال قيم
أكبر محليا عند الحاجة.

## الدوال

| الدالة | الغرض |
| --- | --- |
| `apply_touch_button_defaults(button)` | يرفع الحد الأدنى لارتفاع الزر، يضبط المؤشر وحجم الأيقونة |
| `apply_touch_input_defaults(widget)` | يرفع ارتفاع الحقول النصية والرقمية ويضبط خطا مناسبا |
| `apply_touch_table_defaults(table)` | يضبط ارتفاع الصفوف، اختيار الصف، والتمرير الحركي |
| `touch_button_stylesheet()` | QSS قابل لإضافته للحوار أو الشاشة |
| `touch_input_stylesheet()` | QSS للحقول |
| `touch_table_stylesheet()` | QSS للجداول |
| `is_touch_mode_enabled(config)` | يقرأ `touch_mode` من إعداد اختياري، والافتراضي مفعل |

## طريقة الاستعمال

داخل أي حوار جديد:

```python
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)

apply_touch_input_defaults(self.inp_name)
apply_touch_button_defaults(self.btn_save, primary=True)
apply_touch_button_defaults(self.btn_cancel)
apply_touch_table_defaults(self.table)
```

ولا يزال مطلوبا إضافة زر `Clavier` أو `Pavé numérique` حسب نوع الحقول.
هذه الدوال تضبط القياسات فقط؛ لا تستبدل قواعد `TUX-02` الخاصة بالكيبورد
والحوارات.

## متى نطبقها؟

- كل حوار جديد.
- أي حوار يتم تعديله ضمن خطة `TUX`.
- الجداول التي تستعمل باللمس.
- أزرار الحفظ، الإلغاء، الطباعة، التصدير، الدفع، والحذف.

## ما لا تفعله هذه المرحلة

هذه المرحلة لا تغير كل الشاشات دفعة واحدة ولا تفرض stylesheet عاما على
التطبيق. هي توفر أساسا آمنا تستعمله المراحل التالية تدريجيا:

- `TUX-02`: قاعدة الحوارات والكيبورد.
- `TUX-03`: الدخول وتغيير الحساب.
- `TUX-04`: POS.
- `TUX-05` وما بعده: العملاء، المخزون، الموردون، المالية، والتقارير.
