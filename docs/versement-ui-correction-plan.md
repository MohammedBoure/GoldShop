# خطة تصحيح واجهات الـ Versements

هذه الوثيقة تكمل [سياسة ترقيم ووثائق الـ Versements](versement-numbering-policy.md).

> تنبيه: الخطة أدناه تخص التصميم المطلوب الجديد. الواجهات الحالية لا تطبق كل
> هذه القواعد بعد.

## الهدف

يجب أن يفهم المستخدم الفرق بين:

- `FACTURE`: بيع نهائي.
- `VERSEMENT`: عملية شراء بالتقسيط أو مال حر.
- `PAIEMENT_VERSEMENT`: دفعة داخل عملية `VERSEMENT`.
- `CREDIT_CLIENT`: مسار مستقل.

أهم تصحيح مطلوب: عدم عرض عملية `VERSEMENT` كأنها `FACTURE`، وعدم جعل رقم
`FACTURE` ورقم `VERSEMENT` من نفس السلسلة.

## حالات التنفيذ

- `لم يبدأ`: لم يطبق التصميم الجديد بعد.
- `قيد التصميم`: توجد وثائق أو قرارات، لكن التنفيذ لم يبدأ.
- `قيد التنفيذ`: بدأ تعديل الكود.
- `منجز`: توجد اختبارات وتحقق بصري/وظيفي.

الحالة العامة حاليا: `قيد التنفيذ`.

## حالة هذه المرحلة

تم إنجاز أساس backend الذي تحتاجه الواجهات:

- إنشاء `VERSEMENT` كوثيقة مستقلة عن `FACTURE`.
- تسجيل `PAIEMENT_VERSEMENT` كدفعات داخلية لا تستهلك رقم `VERSEMENT` جديد.
- منع إنشاء `FACTURE` من `create_sale_transaction` عند الدفع غير الكامل.
- إضافة قراءة `VERSEMENT` وتفاصيل دفعاته من managers.
- ربط حركات الصندوق بـ `versement_id` و`versement_payment_id` بدون حجز أرقام.

تم أيضا إنجاز مسار POS الأساسي: البيع الكامل يبقى `Facture payee`، والدفع غير
الكامل ينشئ `Versement` مع دفعات داخلية، والدفع اللاحق على منتج مرتبط بـ
`Versement` يضاف إلى نفس العملية. ما زالت الواجهات الأخرى تحتاج التصحيح حسب
الأولويات أدناه، خصوصا سجل المبيعات وPDF وواجهة العميل.

## الأولوية الأولى: نموذج العملية في الواجهة

الحالة: `منجز جزئيا`.

تم إنجازه:

- `quick checkout`: الدفع الكامل ينشئ facture فقط، والدفع غير الكامل ينشئ
  `Versement` بدل facture جزئية.
- `multi-currency checkout`: الدفع الكامل بعدة عملات يبقى facture فقط، والدفع
  غير الكامل يمر عبر `Versement`.
- `reserved item flow`: إذا كان المنتج مرتبطا بـ `Versement` مفتوح، تضاف
  الدفعة كـ `PAIEMENT_VERSEMENT` داخله بدل إنشاء `Versement` جديد.
- `payment_distribution_dialog`: تستعمل فقط لتوزيع دفعة غير مكتملة، ولا تكتب
  في قاعدة البيانات.
- النصوص الأساسية أصبحت تفرق بين:
  - `Confirmer la facture payee`
  - `Creer un versement`
  - `Ajouter un paiement au versement`
  - `Versement complet - creer facture`

المتبقي:

- مراجعة تجربة المستخدم بصريا داخل التطبيق الحقيقي بعد تصحيح سجل المبيعات وPDF.
- تحسين مسار إنشاء facture بعد اكتمال `Versement` حتى يظهر من شاشة تفاصيل
  `Versement` وليس فقط من مسار POS.

الملفات المرشحة:

- `ui/widgets/sales/POS/pos_checkout_manager.py`
- `ui/widgets/sales/POS/pos_reserved_item_handler.py`
- `ui/widgets/sales/payment_distribution_dialog.py`
- `ui/widgets/sales/multi_currency_dialog/`

المطلوب:

- عند البيع الكامل، تظهر العملية كـ `Facture payee`.
- عند الدفع الجزئي، تظهر العملية كـ `Versement` وليس كـ `Facture partielle`.
- الدفعة الأولى تعرض كـ `Paiement du versement`.
- الدفعات التالية تضاف إلى نفس `Versement`.
- لا تظهر نافذة توزيع الدفع الجزئي في البيع الكامل.
- استعمال `versement libre` في شراء يجب أن يظهر كتحويل من رصيد حر إلى ملف
  `Versement` أو إلى بيع مكتمل حسب الحالة.

## الأولوية الثانية: سجل المبيعات والـ versements

الحالة: `قيد التنفيذ`.

تم إنجازه في هذه المرحلة:

- مصدر سجل المبيعات أصبح يميز بين صف `FACTURE` وصف `VERSEMENT` كوثائق كبيرة.
- `VERSEMENT_PRODUIT` و`VERSEMENT_POIDS` و`VERSEMENT_LIBRE` تظهر كصفوف
  versement مستقلة، وليست كدفعات داخلية.
- أضيف فلتر نوع الوثيقة: factures، versements produit، versements poids،
  versements libres، وcredit client كمسار مستقل.
- `Bon de Versement` صار مرتبطا بصفوف `VERSEMENT`، بينما `PDF Facture` يبقى
  مرتبطا بصفوف `FACTURE`.
- نافذة history تقبل `versement_id` وتعرض `PAIEMENT_VERSEMENT` داخل
  `VERSEMENT` بدل إنشاء history وهمي للفاتورة.

المتبقي:

- مراجعة بصرية داخل التطبيق الحقيقي بعد تشغيله على بيانات حقيقية.
- توسيع شاشة تفاصيل `VERSEMENT` إن احتجنا أزرار إلغاء/تخلي أكثر تفصيلا من
  التخلي عن الرصيد الحر المتاح.

الملفات المرشحة:

- `ui/widgets/sales/sales/daily_sales_actions.py`
- `ui/widgets/sales/sales/daily_sales_dialog.py`
- `ui/widgets/sales/sales/payment_history_dialog.py`
- `ui/widgets/sales/sales/invoice_dialogs.py`

المطلوب في الجدول:

- صف `FACTURE` مستقل.
- صف `VERSEMENT` مستقل.
- عدم عرض `PAIEMENT_VERSEMENT` كأنه وثيقة كبيرة إلا داخل تفاصيل `VERSEMENT`.
- زر `Bon de Versement` يظهر لصفوف `VERSEMENT`.
- زر `Facture PDF` يظهر لصفوف `FACTURE`.
- إذا اكتمل `VERSEMENT` ولم تنشأ فاتورة بعد، تظهر حالة تسمح بإنشاء facture.

التفاصيل المطلوبة عند فتح `VERSEMENT`:

- معلومات الزبون.
- المنتج أو الوزن أو كونه رصيدا حرا.
- رقم `VERSEMENT`.
- حالة الدفع.
- مجموع المطلوب.
- مجموع المدفوع.
- المتبقي.
- جدول الدفعات الداخلية.
- زر طباعة `Bon de Versement`.
- زر إنشاء `Facture` عند الاكتمال.

## الأولوية الثالثة: واجهة العميل والمحفظة

الملفات المرشحة:

- `ui/widgets/payment/clients.py`
- `ui/dialogs/customer_detail_dialog/_data_loader.py`
- `ui/dialogs/customer_detail_dialog/_ui_builder.py`
- `ui/dialogs/customer_detail_dialog/_print_handler.py`
- `ui/widgets/partners/clients_tab.py`

المطلوب:

- قسم للـ `Versements` المفتوحة.
- قسم للـ `Versements` المكتملة.
- قسم للـ `Versement libre` المتاح.
- قسم مستقل لـ `Credit client`.
- عند فتح `Versement` تظهر دفعاته الداخلية بوضوح.
- لا تعرض دفعات `PAIEMENT_VERSEMENT` كأموال حرة قابلة للسحب.

## الأولوية الرابعة: الطباعة وPDF

الملفات المرشحة:

- `ui/tools/invoice_generator.py`
- `ui/tools/print_functions.py`
- `ui/dialogs/customer_detail_dialog/_print_handler.py`

المطلوب:

- `Facture` تطبع رقم facture فقط.
- `Bon de Versement` يطبع رقم `Versement` فقط.
- `Bon de Versement` يمكن أن يعرض جدول الدفعات الداخلية.
- `Versement produit` يذكر المنتج أو المنتجات المرتبطة.
- `Versement poids` يذكر الوزن والعيار والسعر المرجعي.
- `Versement libre` يذكر الرصيد الحر والمبلغ المتبقي.
- لا توجد نافذة إدخال رقم يدوي.
- أسماء الملفات تفرق بين:
  - `Facture`
  - `Versement`
  - `Credit`

## الأولوية الخامسة: الفلاتر والبحث

المطلوب:

- فلتر `Factures`.
- فلتر `Versements ouverts`.
- فلتر `Versements payes`.
- فلتر `Versements libres`.
- فلتر `Credit client`.
- البحث برقم facture لا يرجع versement إلا كمرجع مرتبط.
- البحث برقم versement لا يعرضه كفاتورة.
- البحث باسم الزبون يجمع كل الوثائق مع تصنيف واضح.

## الأولوية السادسة: الإلغاء والتصحيح

المطلوب:

- إلغاء `Facture` لا ينشئ `Versement libre` بصمت.
- إلغاء `Versement` يجب أن يوضح مصير المال:
  - إرجاع نقدي.
  - إبقاؤه كـ `Versement libre`.
  - إلغاء العملية فقط إذا لم توجد حركة مالية.
- حذف دفعة داخلية يجب أن يحدث مجموعات `Versement` دون إعادة ترقيم.
- تحويل `Versement` مكتمل إلى `Facture` يجب أن يكون واضحا وغير قابل للتكرار
  بدون قصد.

## الأولوية السابعة: الاختبارات

الحالة: `قيد التنفيذ`.

تمت إضافة/تحديث اختبارات POS والـ backend المرتبطة بهذه المرحلة، وتشغيل مجموعة
مركزة ومجموعة أوسع بنجاح.

يجب إضافة اختبارات تثبت:

- بيع كامل ينشئ `FACTURE` فقط.
- دفع جزئي ينشئ `VERSEMENT` وليس `FACTURE`.
- `VERSEMENT` يحتوي عدة `PAIEMENT_VERSEMENT`.
- اكتمال `VERSEMENT` يسمح بإنشاء `FACTURE` مستقلة.
- أرقام `FACTURE` و`VERSEMENT` منفصلة.
- `Bon de Versement` يطبع للمنتج والوزن والحر.
- `Credit client` لا يظهر ضمن versements العادية.

## ترتيب التنفيذ المقترح

1. تثبيت schema ونموذج البيانات الجديد.
2. فصل الترقيم في backend.
3. تعديل POS لإنشاء `VERSEMENT` عند الدفع الجزئي. `منجز جزئيا`
4. إضافة شاشة/تفاصيل `Versement`.
5. تعديل إنشاء `Facture` بعد اكتمال `Versement`.
6. تصحيح سجل المبيعات والعميل.
7. تصحيح PDF والحراري.
8. إضافة الاختبارات. `قيد التنفيذ`
9. تحديث الوثائق بعد كل مرحلة.
