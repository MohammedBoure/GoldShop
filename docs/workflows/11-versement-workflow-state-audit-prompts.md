# Prompts مراجعة وتنظيف Workflow Point de vente / Versements / Factures

هذه الوثيقة هي prompts عملية لمراجعة حالة المشروع الحالية مقارنة بالوثيقة:

- `docs/domains/versements/03-point-de-vente-versement-workflow.md`

الهدف ليس إعادة بناء النظام من الصفر. الكود الحالي يحتوي بالفعل على أجزاء مهمة من النظام الجديد: `ClientVersements`, `ClientVersementItems`, `ClientVersementPayments`, إنشاء facture من versement، عكس paiement، فلاتر daily sales، permissions، وطباعات PDF/thermal. المطلوب من هذه prompts هو التأكد أن هذه الأجزاء تعمل معاً بشكل صحيح ونظيف، وأن الواجهات لا تعرض حالة قديمة أو ملغاة كأنها نشطة.

## Snapshot سريع للحالة الحالية

ما يبدو موجوداً في المشروع حالياً:

- Backend top-level versements في `database/client_payment_manager/versements.py`.
- Paiements داخلية في `ClientVersementPayments`.
- Multi-produits عبر `ClientVersementItems`.
- عكس paiement بدون حذف الأصل عبر `reverse_versement_payment(...)`.
- منع عكس paiement مربوط بفاتورة إلا بعد regularisation.
- إنشاء facture من versement مكتمل عبر `SaleWriter.create_facture_from_versement(...)`.
- ربط facture الناتجة بـ `source_versement_id` و`linked_sale_id`.
- حذف/إلغاء facture مع archive وإزالة من العرض النشط عبر `SaleWriter.delete_sale(...)`.
- daily sales lazy loading وفلاتر للـ factures/versements/libres.
- Dialog لعرض history، إضافة paiement، إنشاء facture، عكس paiement، وregularisation.
- صلاحيات versement الأساسية موجودة في permission catalog/tests.
- اختبارات كثيرة موجودة حول numbering, printing, daily activity, reversal, POS.

مناطق تحتاج audit جاد:

- ضمان أن كل مسارات POS لا تنشئ facture جزئية عند الدفع غير الكامل.
- توحيد سياسة إنشاء facture بعد اكتمال versement: هل تلقائية دائماً أم بأكشن واضح؟ يجب أن تكون idempotent في كل الحالات.
- التحقق من multi-produits: توزيع الدفعة والوزن الباقي يجب أن يكون per item وليس global فقط.
- التأكد أن كل paiement يستعمل سعر يومه ولا يعاد تقييمه بسعر لاحق.
- التأكد أن Bon de Versement يعرض كل التفاصيل المطلوبة لكل منتج ولكل دفعة.
- التأكد أن facture/versement الملغى لا يبقى في القوائم النشطة.
- التأكد أن أثر الصندوق audit-able بعد التصحيح أو الإرجاع.
- التأكد أن permissions الجديدة تغطي كل الأزرار والمسارات، وليس فقط daily sales.

## Prompt 1: Audit شامل بدون تعديل

```text
راجع المشروع الحالي مقارنة بالوثيقة:

- `docs/domains/versements/03-point-de-vente-versement-workflow.md`

لا تعدل أي ملف في هذه المرحلة. اكتب تقرير audit فقط.

اقرأ أولاً:

- `database/client_payment_manager/versements.py`
- `database/sales_manager/sale_writer.py`
- `database/sales_manager/sale_payment_processor.py`
- `database/sales_manager/sale_reader.py`
- `database/base/tables.py`
- `database/base/views_indexes.py`
- `ui/widgets/sales/POS/pos_checkout_manager.py`
- `ui/widgets/sales/POS/pos_reserved_item_handler.py`
- `ui/widgets/sales/POS/pos_inventory_loader.py`
- `ui/widgets/sales/sales/daily_sales_actions.py`
- `ui/widgets/sales/sales/payment_history_dialog.py`
- `ui/tools/invoice_generator.py`
- `ui/tools/print_functions.py`
- `permissions_catalog.py`
- `permission_profiles.py`

اكتب جدولاً بهذه الأعمدة:

- المطلوب من الوثيقة.
- موجود حالياً؟
- مكان التنفيذ.
- درجة الثقة: high / medium / low.
- الخطر أو الفجوة.
- الاختبار الحالي إن وجد.
- الاختبار الناقص إن وجد.

ركز على هذه المحاور:

- `VERSEMENT_LIBRE`.
- `VERSEMENT_PRODUIT`.
- multi-produits.
- paiement بسعر يومه.
- إنشاء facture بعد اكتمال versement.
- عكس paiement داخل versement.
- regularisation عند وجود facture مرتبطة.
- إخفاء الملغى من القوائم النشطة.
- Bon de Versement PDF وthermal.
- permissions.
- traces/audit/cashbox.

شرط القبول:

- لا تقدم اقتراحاً عاماً فقط.
- اربط كل ملاحظة بملف أو دالة.
- لا تعتبر وجود test كافياً إذا كان مسار UI الحقيقي لا يستخدم نفس الدالة.
```

## Prompt 2: تثبيت سياسة POS بين facture و versement

```text
راجع مسار POS بالكامل وتأكد أن point de vente يطبق القاعدة التجارية الأخيرة:

- الدفع الكامل = `FACTURE`.
- الدفع غير الكامل = `VERSEMENT_PRODUIT`.
- الدفعة اللاحقة لمنتج محجوز = `ClientVersementPayments` داخل نفس versement.
- `VERSEMENT_LIBRE` هو رصيد حر لا يصبح facture وحده.

اقرأ:

- `ui/widgets/sales/POS/pos_checkout_manager.py`
- `ui/widgets/sales/POS/pos_reserved_item_handler.py`
- `ui/widgets/sales/POS/pos_inventory_loader.py`
- `database/sales_manager/sale_writer.py`
- `database/sales_manager/sale_payment_processor.py`
- `database/client_payment_manager/versements.py`
- `test/pos/test_payment_logic.py`
- `test/pos/test_payment_dialogs.py`
- `test/test_versement_backend_managers.py`

المطلوب:

- استخرج كل مسار يمكنه إنشاء sale أو versement.
- حدد هل المسار ينشئ facture أو versement أو paiement داخلي.
- تأكد أن الدفع الجزئي من POS لا ينتج facture جزئية.
- تأكد أن `create_sale_transaction(...)` لا يستعمل من UI لإنشاء facture جزئية جديدة.
- إن كان backend يسمح جزئياً بذلك لأسباب legacy، وثقه وضع test يحمي UI من استعماله في المسار الجديد.
- تأكد أن المنتج المحجوز مسبقاً يقرأ `client_versement_id` ويضيف الدفعة لنفس versement.
- تأكد أن عدم وجود versement قديم لا يسقط إلى مسار legacy خاطئ بدون تحذير واضح.

أضف أو صحح اختبارات تغطي:

- بيع كامل DZD فقط -> facture فقط.
- بيع كامل multi-currency -> facture فقط.
- دفع جزئي DZD -> versement produit فقط.
- دفع جزئي multi-currency -> versement produit فقط.
- دفعة لاحقة لمنتج محجوز -> paiement داخل نفس versement.
- إكمال versement من POS -> إنشاء facture مرة واحدة فقط.

شرط القبول:

- لا يوجد مسار UI جديد ينشئ `Sales` بحالة `Partial` بدل `ClientVersements`.
- لا يوجد إنشاء facture مرتين لنفس versement.
- الاختبارات تثبت الفرق بين full checkout وpartial checkout.
```

## Prompt 3: Audit multi-produits والتوزيع per item

```text
راجع دعم versement لعدة منتجات وتأكد أن التوزيع لا يخلط أوزان المنتجات.

اقرأ:

- `database/client_payment_manager/versements.py`
- `ui/widgets/sales/POS/pos_checkout_manager.py`
- `ui/widgets/sales/POS/pos_inventory_loader.py`
- `database/sales_manager/sale_reader.py`
- `ui/widgets/sales/sales/payment_history_dialog.py`
- `ui/widgets/sales/sales/daily_sales_actions.py`
- `ui/tools/invoice_generator.py`
- `ui/tools/print_functions.py`
- `test/test_versement_backend_managers.py`
- `test/pos/test_payment_logic.py`
- `test/sales/test_documents.py`
- `test/sales/test_views_and_dialogs.py`

المطلوب:

- تأكد أن `ClientVersementItems` يخزن total/paid/remaining لكل منتج.
- تأكد أن إضافة paiement لمنتج معين تحدث `ClientVersementItems` الصحيح فقط.
- تأكد أن `get_open_product_versement_for_inventory(...)` يرجع بيانات المنتج نفسه لا global فقط.
- تأكد أن POS يعرض الوزن الأصلي والوزن الباقي بشكل منفصل.
- تأكد أن Bon de Versement يعرض جدولاً per item:
  - article.
  - poids total.
  - montant total.
  - paid amount.
  - paid weight.
  - remaining amount.
  - remaining weight.
- تأكد أن الإجمالي العام لا يستبدل تفاصيل المنتجات.

أضف test scenario:

- منتج A: 5g، قيمة 50000.
- منتج B: 3g، قيمة 30000.
- paiement أول موزع 20000 على A و10000 على B.
- paiement لاحق يكمل B فقط.
- تحقق أن B يصبح delivered/paid بينما A يبقى له reste.
- تحقق أن Bon de Versement لا يعرض نفس remaining_weight للمنتجين.

شرط القبول:

- كل منتج يحتفظ بحالته وباقيه.
- لا يوجد fallback ينسخ `v.remaining_weight` إلى كل item.
- الطباعة والواجهة تعرضان per item بوضوح.
```

## Prompt 4: Audit سعر اليوم لكل paiement

```text
راجع كيف يحسب النظام وزن paiement في `VERSEMENT_PRODUIT`.

القاعدة:

- كل paiement يقيم بسعر اليوم الذي حصل فيه.
- الدفع القديم لا يعاد تقييمه بسعر اليوم الحالي.
- الوزن المدفوع لكل paiement يبقى محفوظاً أو قابلاً لإعادة القراءة من السجل.

اقرأ:

- `ui/widgets/sales/POS/pos_reserved_item_handler.py`
- `ui/widgets/sales/POS/pos_checkout_manager.py`
- `ui/widgets/sales/sales/payment_history_dialog.py`
- `database/client_payment_manager/versements.py`
- `database/sales_manager/sale_payment_processor.py`
- `database/base/tables.py`
- `test/pos/test_payment_logic.py`
- `test/sales/test_views_and_dialogs.py`

المطلوب:

- حدد أين يحسب `paid_weight`.
- حدد هل يتم حفظ السعر المرجعي لكل paiement أم فقط `paid_weight`.
- إذا لم يكن السعر محفوظاً، قرر هل نحتاج حقل `metal_rate_reference` في payment أو يكفي حفظ paid_weight مع تاريخ الدفع.
- تأكد أن إضافة paiement لاحق لا تعيد حساب `paid_weight` للدفعات السابقة.
- تأكد أن عكس paiement يستعمل `paid_weight` الأصلي لذلك paiement.
- تأكد أن PDF/history لا يعرض سعر اليوم الحالي كأنه سعر paiement قديم.

أضف tests:

- paiement 1 بسعر 10000 DA/g.
- paiement 2 بسعر 12000 DA/g.
- paid_weight = مجموع كل دفعة بسعرها.
- reverse paiement 1 يرجع فقط وزن paiement 1.
- Bon de Versement يعرض التاريخ والوزن لكل paiement.

شرط القبول:

- لا يوجد أي recalc global باستعمال آخر rate.
- history واضح بما يكفي لفهم سبب الوزن المدفوع.
```

## Prompt 5: توحيد إنشاء facture عند اكتمال versement

```text
راجع كل المسارات التي تنشئ facture من versement مكتمل.

اقرأ:

- `database/sales_manager/sale_writer.py`
- `database/sales_manager/sale_reader.py`
- `ui/widgets/sales/POS/pos_reserved_item_handler.py`
- `ui/widgets/sales/sales/payment_history_dialog.py`
- `ui/widgets/sales/sales/daily_sales_actions.py`
- `test/test_versement_backend_managers.py`
- `test/pos/test_payment_logic.py`
- `test/sales/test_views_and_dialogs.py`

المطلوب:

- حدد كل مكان يستدعي `create_facture_from_versement(...)`.
- قرر السياسة النهائية:
  - إنشاء تلقائي مباشرة عند الدفع النهائي، أو
  - عرض إجراء واضح للمستخدم.
- إذا أبقينا الإنشاء التلقائي، اجعله idempotent تماماً.
- إذا أبقينا الزر أيضاً، يجب أن يظهر فقط إذا لم توجد facture مرتبطة.
- تأكد أن `linked_sale_id` و`source_versement_id` يتم تحديثهما معاً.
- تأكد أن facture تظهر في daily sales وفواتير العميل بعد الإنشاء.
- تأكد أن Bon de Versement بعد الفوترة يعرض رقم facture الرسمي `F-*`.

أضف tests:

- اكتمال versement ينشئ facture.
- تكرار نفس action يرجع نفس sale_id ولا ينشئ ثانية.
- facture الناتجة تظهر في reader/list.
- `facture_number` الرسمي يظهر ولا يظهر id تقني.
- linked facture cancellation يعيد versement إلى `PAID` أو الحالة المتفق عليها بدون active facture.

شرط القبول:

- لا توجد facture مزدوجة لنفس versement.
- لا توجد حالة PAID مكتملة مخفية ولا facture لها.
- لا يوجد عرض `#00321` مكان `F-000006` إذا الرقم الرسمي موجود.
```

## Prompt 6: Audit إلغاء facture وظهور السجلات النشطة

```text
راجع قاعدة "في حال إزالة versement أو facture تزول من أمام المستخدم".

اقرأ:

- `database/sales_manager/sale_writer.py`
- `database/client_payment_manager/versements.py`
- `database/deletion_archive.py`
- `database/base/views_indexes.py`
- `database/sales_manager/sale_reader.py`
- `ui/widgets/sales/sales/daily_sales_actions.py`
- `ui/widgets/sales/sales/payment_history_dialog.py`
- `test/test_versement_backend_managers.py`
- `test/sales/test_daily_activity.py`
- `test/sales/test_views_and_dialogs.py`
- `test/inventory/test_sale_writer.py`

المطلوب:

- حدد هل الإلغاء soft status أم archived hard delete.
- تأكد أن active lists لا تعرض المحذوف/الملغى.
- تأكد أن audit/archive يحتفظ بالأثر.
- تأكد أن حذف facture الناتجة عن versement يفصل `linked_sale_id` ويعيد versement لحالة قابلة للتصحيح.
- تأكد أن حذف versement يزيله من الواجهة النشطة ويؤرشفه.
- تأكد أن MoneyTransactions لا تبقى orphan visible كعملية active خاطئة.

أضف tests:

- delete_sale لفاتورة عادية -> لا تظهر في daily sales active.
- delete_sale لفاتورة من versement -> facture تختفي، versement يظهر كـ paid/correctable حسب السياسة.
- delete_versement -> لا يظهر في ClientDocumentsView ولا daily sales.
- archive يحتوي payload كافياً للتدقيق.

شرط القبول:

- المستخدم لا يرى المحذوف كعملية نشطة.
- الإدارة تستطيع تتبع الأثر من archive/logs.
```

## Prompt 7: Audit عكس paiement داخل versement

```text
راجع عكس paiement داخل versement من النهاية للنهاية.

اقرأ:

- `database/client_payment_manager/versements.py`
- `ui/widgets/sales/sales/payment_history_dialog.py`
- `ui/widgets/sales/sales/daily_sales_actions.py`
- `test/test_versement_backend_managers.py`
- `test/sales/test_views_and_dialogs.py`

المطلوب:

- تأكد أن `reverse_versement_payment(...)` لا يحذف paiement الأصلي.
- تأكد أنه ينشئ row correction/negative واضح.
- تأكد أنه لا يتعامل مع cashbox مباشرة عند reversal.
- تأكد أنه يمنع reversal مرتين.
- تأكد أنه يحرر source free versement عند عكس paiement مصدره `VERSEMENT_LIBRE`.
- تأكد أنه يحدث paid_amount/paid_weight/status.
- تأكد أنه يحدث item paid_weight والInventory عند عكس وزن.
- تأكد أن dialog يعرض سبب عدم قابلية reversal عند عدم وجود payments reversible.
- تأكد أن linked facture blocker يفتح regularisation وليس رسالة غامضة.

أضف tests:

- cash payment reversal.
- free-versement source release.
- weight-only reversal releases item.
- double reversal rejected.
- linked facture reversal blocked until regularisation.
- UI shows diagnostics when no reversible payment.

شرط القبول:

- correction تبقى في history.
- totals/status صحيحة بعد كل reversal.
- لا توجد cash refund مباشرة من هذا المسار.
```

## Prompt 8: Audit Versement libre كرصيد حر

```text
راجع `VERSEMENT_LIBRE` باعتباره مالاً يحفظه المتجر للزبون.

اقرأ:

- `database/client_payment_manager/versements.py`
- `ui/widgets/sales/POS/pos_client_manager.py`
- `ui/widgets/sales/POS/pos_checkout_manager.py`
- `ui/widgets/sales/wallet_source_selection_dialog.py`
- `ui/dialogs/customer_detail_dialog/*`
- `ui/widgets/sales/sales/daily_sales_actions.py`
- `ui/widgets/sales/sales/payment_history_dialog.py`
- `test/customers/test_clients_and_payments.py`
- `test/pos/test_payment_logic.py`
- `test/sales/test_views_and_dialogs.py`

المطلوب:

- تأكد أن إنشاء versement libre يسجل top-level document.
- تأكد أن الرصيد المتاح = total_amount - used_amount - corrections.
- تأكد أن استعمال الرصيد في شراء ينقص المتاح ولا يتركه متاحاً.
- تأكد أن عكس استعماله يعيد available amount.
- تأكد أن إرجاعه/سحبه يزيله من active balances إذا أصبح صفر.
- تأكد أن weighted/free payload القديم لا يكسر تعريف versement libre الجديد.
- إذا كان النظام يدعم وزن داخل versement libre، وثق هل هو metadata فقط أم رصيد وزن حقيقي.

أضف tests:

- create free versement -> يظهر في available balances.
- consume partial -> remaining صحيح.
- consume full -> لا يظهر كavailable.
- reverse consumed payment -> يعود available.
- withdraw/free correction -> لا يظهر active ويظهر في audit.

شرط القبول:

- لا يختلط versement libre مع credit client.
- لا يختلط versement libre مع versement produit.
- واجهة العميل وPOS يعرضان الرصيد الحر بوضوح.
```

## Prompt 9: Audit الطباعة A4 وThermal

```text
راجع كل قوالب الطباعة مقارنة بالوثيقة الأخيرة.

اقرأ:

- `ui/tools/invoice_generator.py`
- `ui/tools/print_functions.py`
- `ui/widgets/sales/sales/daily_sales_actions.py`
- `ui/widgets/settings/pdf_printer_tab.py`
- `ui/widgets/settings/thermal_printer_tab.py`
- `test/sales/test_documents.py`
- `test/sales/test_views_and_dialogs.py`

المطلوب:

- Facture تطبع رقم facture الرسمي فقط.
- Bon de Versement يطبع رقم versement الرسمي.
- إذا كان Bon de Versement مرتبطاً بفاتورة، يعرض رقم facture كمرجع ثانوي فقط.
- لا يطبع id تقني مثل `00321` إذا يوجد `F-*`.
- Bon de Versement multi-produits يعرض detail per item.
- تاريخ facture في PDF عند الطباعة يتبع سياسة التسليم: تاريخ ووقت التحرير/الطباعة، وليس تاريخ إنشاء العملية إذا كان المطلوب كذلك.
- إعدادات PDF والthermal تستخدم نفس مصدر البيانات ولا تخلط القوالب.

أضف tests:

- facture from versement prints `F-*`.
- product versement before facture prints `V-*` ولا يخترع facture.
- product versement after facture prints `V-*` ومعه reference `F-*`.
- free versement prints `V-*` وقيمة الرصيد.
- thermal matches A4 في الأرقام الأساسية.

شرط القبول:

- لا توجد نافذة إدخال رقم يدوي.
- لا توجد أرقام legacy خاطئة في الوثائق الجديدة.
- A4 وthermal يعرضان نفس الحقيقة التجارية.
```

## Prompt 10: Audit permissions والواجهات الجديدة

```text
راجع نظام الصلاحيات مع كل الأزرار الجديدة في versement workflow.

اقرأ:

- `permissions_catalog.py`
- `permission_profiles.py`
- `ui/widgets/settings/users_view.py`
- `ui/widgets/sales/POS/*`
- `ui/widgets/sales/sales/daily_sales_actions.py`
- `ui/widgets/sales/sales/payment_history_dialog.py`
- `test/application/test_security_and_permissions.py`
- `test/sales/test_views_and_dialogs.py`

المطلوب:

- تأكد أن كل action لها `permission_key` واضح:
  - view versement.
  - create/add versement.
  - print bon.
  - create facture from versement.
  - reverse payment.
  - regularise linked facture.
  - withdraw free versement.
- تأكد أن POS buttons ليست خارج الصلاحيات.
- تأكد أن sales counter profile يملك صلاحيات العمل اليومية المناسبة.
- تأكد أن supervisor/admin فقط يملك عكس paiement أو regularisation الحساسة إذا كانت هذه السياسة.
- تأكد أن users_view يعرض هذه الصلاحيات في الشجرة ويمكن البحث عنها.

أضف tests:

- static catalog contains keys.
- profiles include expected keys.
- buttons disable/hide correctly without permission.
- action methods block direct call without permission.

شرط القبول:

- لا يوجد زر جديد يعمل بدون صلاحية.
- لا توجد صلاحية موجودة في الكود لكنها غير ظاهرة في users_view.
```

## Prompt 11: Audit daily sales وClientDocumentsView

```text
راجع daily sales وClientDocumentsView كواجهة الحقيقة اليومية.

اقرأ:

- `database/base/views_indexes.py`
- `database/sales_manager/sale_reader.py`
- `ui/widgets/sales/sales/daily_sales_actions.py`
- `ui/widgets/sales/sales/daily_sales_ui.py`
- `test/sales/test_daily_activity.py`
- `test/test_versement_backend_managers.py`

المطلوب:

- تأكد أن activity rows تفرق بين:
  - `FACTURE`.
  - `VERSEMENT` top-level.
  - `VERSEMENT_LIBRE`.
  - `VERSEMENT_PRODUIT`.
  - `CREDIT_CLIENT`.
- تأكد أن `PAIEMENT_VERSEMENT` لا يظهر كوثيقة كبيرة مستقلة، بل داخل history أو ضمن activity بطريقة مفهومة فقط.
- تأكد أن cancelled/abandoned/fully reversed لا يظهر كactive.
- تأكد أن lazy loading لا يسقط rows أو يكررها عند next/previous.
- تأكد أن أزرار action تظهر حسب document_type الصحيح.
- تأكد أن البحث برقم facture لا يرجع versement خاطئ والعكس.

أضف tests:

- filter FACTURE يرجع factures فقط.
- filter VERSEMENT_PRODUIT يرجع versements produit فقط.
- filter VERSEMENT_LIBRE يرجع free فقط.
- cancelled rows hidden by default.
- next/previous paging keeps order and count.
- row actions are correct for facture vs versement.

شرط القبول:

- لا يوجد row واحد يتصرف كfacture وversement معاً.
- لا يوجد id تقني مكان document_number الرسمي.
```

## Prompt 12: Tests نهائية للـ workflow الكامل

```text
بعد تنفيذ التصحيحات، شغل الاختبارات المستهدفة ثم الاختبارات الكاملة.

ابدأ بـ:

```powershell
venv\Scripts\python.exe -m unittest -b test.test_versement_backend_managers test.test_versement_numbering_policy test.pos.test_payment_logic test.pos.test_payment_dialogs test.sales.test_daily_activity test.sales.test_views_and_dialogs test.sales.test_documents test.application.test_security_and_permissions
```

ثم شغل كل الاختبارات:

```powershell
venv\Scripts\python.exe -m unittest discover -s test -b
```

المطلوب من التقرير:

- عدد الاختبارات الناجحة.
- أي failures مع اسم test كامل.
- هل الفشل متعلق بالworkflow أم قديم/غير مرتبط.
- هل يوجد warning أو logging error.
- هل يوجد test مفقود لحالة مهمة من الوثيقة.

شرط القبول:

- لا يوجد regression في POS/versements/factures.
- لا يوجد logging traceback.
- لا يوجد prompt يدوي لإدخال أرقام PDF.
- لا توجد وثيقة نشطة ملغاة ظاهرة للمستخدم.
```

## ترتيب التنفيذ المقترح

1. Prompt 1: audit شامل بدون تعديل.
2. Prompt 2: تثبيت POS full vs partial.
3. Prompt 3: multi-produits per item.
4. Prompt 4: سعر اليوم لكل paiement.
5. Prompt 5: إنشاء facture عند اكتمال versement.
6. Prompt 6: إخفاء المحذوف/الملغى من active views.
7. Prompt 7: عكس paiement داخل versement.
8. Prompt 8: versement libre كرصيد حر.
9. Prompt 9: A4/thermal.
10. Prompt 10: permissions.
11. Prompt 11: daily sales/view consistency.
12. Prompt 12: الاختبارات النهائية.

## قاعدة مهمة أثناء التنفيذ

لا تحذف الأثر التاريخي لتصحيح الواجهة. إذا احتاج المستخدم ألا يرى العملية أمامه، اجعلها تختفي من active views فقط، واترك الأثر في archive أو history أو correction rows حسب نوع العملية.
