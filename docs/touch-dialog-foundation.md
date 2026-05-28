# Touch Dialog Foundation

هذه الوثيقة تنفذ أساس `TUX-02`: قاعدة مشتركة للحوارات التي يجب أن تعمل
بشكل مريح على شاشة لمس. الكود موجود في:

```text
ui/dialogs/touch_dialog.py
```

## `TouchDialogMixin`

يوفر `TouchDialogMixin` وظائف مشتركة لأي `QDialog`:

| الوظيفة | الغرض |
| --- | --- |
| `setup_touch_dialog()` | يطبق هامش وتباعد وحجم مناسب للحوار |
| `set_touch_size()` | يضبط أحجام `compact`, `large`, `fullscreen` |
| `add_keyboard_button()` | ينشئ زر `Clavier` مربوطا بـ `VirtualKeyboardDialog` |
| `create_numpad_button()` | ينشئ زر `123` أو `Pavé numérique` بجانب حقل رقمي |
| `open_numpad_for()` | يفتح `VirtualNumpad` في direct mode للحقل المستهدف |
| `create_touch_footer()` | ينشئ footer ثابت بأزرار `Valider` و`Annuler` وأزرار إضافية |
| `mark_dirty()` / `clear_dirty()` | تتبع تغييرات غير محفوظة |
| `confirm_discard_changes()` | يسأل قبل إغلاق حوار فيه بيانات غير محفوظة |

## أمثلة مبدئية مطبقة

تم تطبيق الأساس على مثالين صغيرين:

- `ui/activation_dialog.py`: زر `Clavier` لحقل مفتاح التفعيل، حجم لمس،
  وتتبع تغييرات قبل الإغلاق.
- `ui/dialogs/margin_update.py`: أزرار `Pavé numérique` بجانب الحقول
  الرقمية، footer ثابت، وأحجام لمس.

هذه ليست نهاية خطة اللمس. الهدف من هذه المرحلة هو تثبيت النمط الذي ستستعمله
المراحل التالية في POS والعملاء والمخزون والموردين والمالية.

## قاعدة استعمال

أي حوار جديد أو حوار يتم تعديله ضمن خطة `TUX` يجب أن يبدأ بهذا النمط:

```python
class MyDialog(TouchDialogMixin, QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.build_ui()
        self.setup_touch_dialog(size="large", dirty_tracking=True)
```

ثم:

- أضف `self.add_keyboard_button(...)` لأي إدخال نصي.
- أضف `self.create_numpad_button(...)` بجانب كل إدخال رقمي.
- استعمل `create_touch_footer()` لأزرار الحفظ والإلغاء.
- استعمل `mark_dirty()` عند تغيير الحقول المهمة.

## ملاحظة

الـ mixin لا يغني عن validation ولا عن summary للعمليات الحساسة. هذه
المتطلبات تبقى إلزامية في كل حوار مالي أو معدني.
