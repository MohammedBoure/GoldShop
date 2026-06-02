# Prompts تنفيذ نظام Versement الجديد

هذه الوثيقة تجمع prompts جاهزة ومنظمة لتصحيح البرنامج بالكامل حسب الفهم التجاري الجديد:

- `VERSEMENT` هو وثيقة/عملية شراء مستقلة بالتقسيط أو رصيد حر.
- كل `VERSEMENT` يمكن أن يحتوي عدة دفعات داخلية اسمها `PAIEMENT_VERSEMENT`.
- `FACTURE` وثيقة بيع نهائية مستقلة.
- البيع الكامل المباشر ينشئ `FACTURE` فقط.
- الشراء غير المكتمل ينشئ `VERSEMENT` فقط، وبعد اكتماله يمكن إنشاء `FACTURE`.
- ترقيم `FACTURE` مستقل تماما عن ترقيم `VERSEMENT`.
- `CREDIT_CLIENT` مسار مستقل بترقيم مستقل.

قبل تنفيذ أي prompt من هذه الوثيقة، راجع:

- `docs/domains/versements/01-numbering-policy.md`
- `docs/domains/versements/02-ui-correction-plan.md`
- `docs/official/02-sales-and-versements.md`

## قواعد عامة لكل prompts

- لا تعتبر الدفعة الداخلية `PAIEMENT_VERSEMENT` وثيقة `VERSEMENT` جديدة.
- لا تجعل `FACTURE` و`VERSEMENT` يستعملان نفس العداد.
- لا تنشئ `FACTURE` في بداية عملية تقسيط غير مكتملة.
- لا تنشئ `VERSEMENT` عند بيع كامل مدفوع مباشرة.
- لا تطلب من المستخدم إدخال رقم يدوي لطباعة Bon de Versement.
- لا تعيد ترقيم السجلات القديمة.
- لا تحذف أو تنظف بيانات قديمة ضمن هذه المرحلة إلا إذا طلب ذلك صراحة.
- أي migration يجب أن تكون آمنة وقابلة للتشغيل أكثر من مرة.
- أي تعديل يجب أن يحافظ على قراءة البيانات القديمة قدر الإمكان.

## Prompt 1: تثبيت النموذج التجاري في قاعدة البيانات

```text
راجع `database/base/tables.py` وكل مكان ينشئ schema أو views مرتبطة بالمبيعات والدفعات.

الهدف:
تصميم بنية واضحة تفصل بين الوثائق الكبيرة والدفعات الداخلية:
- `FACTURE`: وثيقة بيع نهائية.
- `VERSEMENT`: ملف/وثيقة تقسيط أو رصيد حر.
- `PAIEMENT_VERSEMENT`: دفعة داخلية ضمن `VERSEMENT`.
- `CREDIT_CLIENT`: مسار مستقل.

اقرأ قبل التعديل:
- `database/base/tables.py`
- `database/base/views_indexes.py`
- `database/versement_operations.py`
- `database/client_payment_manager.py`
- `database/sales_manager/sale_writer.py`
- `database/sales_manager/sale_payment_processor.py`
- `database/sales_manager/sale_reader.py`

المطلوب:
- أضف أو جهز بنية تمثل `VERSEMENT` كوثيقة كبيرة مستقلة عن `Sales`.
- أضف أو جهز بنية تمثل `PAIEMENT_VERSEMENT` كدفعات داخل نفس `VERSEMENT`.
- اجعل `VERSEMENT` يدعم الأنواع:
  - `VERSEMENT_PRODUIT`
  - `VERSEMENT_POIDS`
  - `VERSEMENT_LIBRE`
- اجعل `VERSEMENT` يحمل:
  - رقم versement مستقل.
  - client_id.
  - النوع.
  - الحالة: مفتوح، مدفوع، ملغى، محول إلى facture.
  - total_amount أو total_weight حسب النوع.
  - paid_amount.
  - remaining_amount.
  - optional sale/facture link عند إنشاء facture لاحقا.
- اجعل `PAIEMENT_VERSEMENT` يحمل:
  - versement_id.
  - amount.
  - currency/payment method عند الحاجة.
  - cash_box transaction link عند الحاجة.
  - تاريخ الدفع.
  - ملاحظة/مصدر الدفع إن وجد.
- لا تكسر الجداول القديمة `Sales`, `SaleItems`, `ClientPayments`, `MoneyTransactions`.
- إن استعملت الجداول القديمة مؤقتا للتوافق، اجعل الأسماء والحقول الجديدة أوضح ولا تزيد الخلط.
- لا تنقل البيانات القديمة في هذه المرحلة.

شروط القبول:
- قاعدة جديدة تنشأ بدون أخطاء.
- قاعدة موجودة تعمل بدون فشل migration.
- يمكن وجود `FACTURE F-000001` و`VERSEMENT V-000001` في نفس الوقت.
- الدفعات الداخلية لا تحصل على رقم versement جديد.
- الاختبارات تستطيع إنشاء قاعدة اختبار بدون أخطاء.
```

## Prompt 2: فصل الترقيم نهائيا

```text
راجع `database/versement_operations.py` وأي كود يحجز أرقام الوثائق.

الهدف:
فصل عدادات الوثائق:
- عداد خاص بـ `FACTURE`.
- عداد خاص بـ `VERSEMENT`.
- عداد خاص بـ `CREDIT_CLIENT` إذا احتاج رقما.
- لا عداد وثيقة للدفعات الداخلية `PAIEMENT_VERSEMENT` إلا إذا تقرر لاحقا رقم داخلي مختلف، لكنه لا يكون رقم versement.

اقرأ قبل التعديل:
- `database/base/tables.py`
- `database/client_payment_manager.py`
- `database/sales_manager/sale_writer.py`
- `database/sales_manager/sale_payment_processor.py`
- `database/sales_manager/sale_reader.py`
- tests المرتبطة بالـ legacy credit والـ versement.

المطلوب:
- أنشئ دوال واضحة مثل:
  - `ensure_facture_number`
  - `ensure_versement_number`
  - `ensure_credit_client_number`
  - `normalize_document_number`
- لا تجعل `ensure_versement_number` تقبل `FACTURE`.
- لا تجعل `ensure_facture_number` تقبل `VERSEMENT`.
- لا تجعل `PAIEMENT_VERSEMENT` يستهلك رقم `VERSEMENT`.
- حافظ على قراءة الأرقام القديمة، لكن لا تعيد ترقيمها.
- امنع أي طباعة PDF من طلب رقم يدوي من المستخدم.

أمثلة صحيحة:
- بيع كامل مباشر -> `F-000001`
- أول عملية تقسيط -> `V-000001`
- ثاني بيع كامل مباشر -> `F-000002`
- ثاني عملية تقسيط -> `V-000002`
- Credit client -> `CC-000001`

أمثلة خاطئة يجب منعها:
- `F-000001`, ثم `V-000002`, ثم `F-000003`.
- دفعة داخل versement تأخذ `V-000003`.
- بيع كامل مباشر ينشئ رقم `V`.

شروط القبول:
- `FACTURE` و`VERSEMENT` لا يشتركان في نفس sequence.
- `PAIEMENT_VERSEMENT` لا يستهلك رقم `FACTURE` ولا رقم `VERSEMENT`.
- `CREDIT_CLIENT` لا يستهلك رقم `FACTURE` ولا رقم `VERSEMENT`.
- لا يتم تغيير أرقام السجلات القديمة.
```

## Prompt 3: تصحيح managers وقواعد الإنشاء

```text
راجع managers المسؤولة عن إنشاء المبيعات والدفعات.

الملفات الأساسية:
- `database/sales_manager/sale_writer.py`
- `database/sales_manager/sale_payment_processor.py`
- `database/client_payment_manager.py`
- `database/sales_manager/sale_reader.py`
- `database/cash_box_manager.py`
- `database/versement_operations.py`

الهدف:
جعل backend يطبق القاعدة التالية:
- بيع كامل مباشر -> `FACTURE` + حركات صندوق فقط.
- دفع غير كامل عند الشراء -> `VERSEMENT` + أول `PAIEMENT_VERSEMENT`.
- دفع لاحق على نفس العملية -> `PAIEMENT_VERSEMENT` جديد داخل نفس `VERSEMENT`.
- اكتمال `VERSEMENT` -> يسمح بإنشاء `FACTURE` مرتبطة، ولا ينشئها بصمت إلا إذا كان هذا هو قرار الواجهة.
- `VERSEMENT_LIBRE` -> رصيد حر مستقل يمكن طباعة bon له ويمكن استعماله لاحقا.

المطلوب:
- افصل دوال إنشاء `FACTURE` عن دوال إنشاء `VERSEMENT`.
- أضف دالة واضحة لإنشاء `VERSEMENT` جديد.
- أضف دالة واضحة لإضافة `PAIEMENT_VERSEMENT` إلى versement موجود.
- أضف دالة واضحة لتحويل `VERSEMENT` مكتمل إلى `FACTURE`.
- منع `create_sale_transaction` من إنشاء versement عند البيع الكامل.
- منع `add_payment` من إنشاء versement جديد إذا كان الدفع داخليا لversement موجود.
- عند استعمال `VERSEMENT_LIBRE` في شراء:
  - أنقص الرصيد الحر.
  - اربط الاستعمال بالعملية الجديدة بمرجع واضح.
  - لا تترك المال المستعمل ظاهرا كرصيد حر.
- اجعل cash box يسجل حركة المال فقط ولا يحجز أرقام الوثائق.

شروط القبول:
- بيع كامل لا ينتج `VERSEMENT`.
- عملية تقسيط لا تنتج `FACTURE` في البداية.
- الدفعات اللاحقة تظهر داخل نفس `VERSEMENT`.
- عند اكتمال `VERSEMENT` يمكن إنشاء `FACTURE` برقم facture مستقل.
- الرصيد الحر المستعمل لا يبقى متاحا.
```

## Prompt 4: تصحيح POS ومسار الدفع

```text
راجع POS لأنه نقطة القرار بين facture وversement.

الملفات الأساسية:
- `ui/widgets/sales/POS/pos_checkout_manager.py`
- `ui/widgets/sales/POS/pos_reserved_item_handler.py`
- `ui/widgets/sales/POS/pos_inventory_loader.py`
- `ui/widgets/sales/payment_distribution_dialog.py`
- `ui/widgets/sales/multi_currency_dialog/multi_currency_payment_dialog.py`
- `ui/widgets/sales/multi_currency_dialog/_ui_builder.py`

الهدف:
الواجهة يجب أن تفهم الفرق:
- الدفع الكامل = `FACTURE payee`.
- الدفع غير الكامل = `VERSEMENT`.
- أي دفعة إضافية بعد إنشاء versement = `PAIEMENT_VERSEMENT` داخل نفس versement.

المطلوب:
- في quick checkout:
  - إذا كان المبلغ كاملا: أنشئ facture فقط.
  - إذا كان المبلغ ناقصا: أنشئ versement فقط مع أول paiement داخلي.
- في multi-currency checkout:
  - إذا اكتمل المبلغ بعدة عملات: facture فقط.
  - إذا لم يكتمل: versement مع paiements حسب التوزيع.
- في reserved item flow:
  - لا تنشئ facture جزئية.
  - أنشئ أو حدث versement.
  - الدفعات اللاحقة تدخل في نفس versement.
- payment distribution dialog:
  - تستعمل فقط عندما نحتاج توزيع دفعة غير مكتملة على versement.
  - لا تكتب في DB.
  - ترجع بيانات كافية لإنشاء أو تحديث versement.
- عندما يكتمل versement:
  - اعرض للمستخدم إجراء واضحا لإنشاء facture.
  - لا تنشئ facture مرتين.

النصوص المطلوبة:
- بيع كامل: `Confirmer la facture payee`.
- تقسيط: `Creer un versement`.
- دفعة داخلية: `Ajouter un paiement au versement`.
- اكتمال: `Versement complet - creer facture`.

شروط القبول:
- بيع كامل بالدينار فقط لا ينشئ versement.
- بيع كامل بعدة عملات لا ينشئ versement.
- دفع جزئي ينشئ versement لا facture.
- الدفع اللاحق لنفس المنتج لا ينشئ versement جديدا إذا كان المقصود إضافة paiement لنفس العملية.
- لا توجد نافذة إدخال رقم يدوي قبل PDF.
```

## Prompt 5: تصحيح سجل المبيعات وواجهة `ui/widgets/sales/sales`

```text
راجع واجهة سجل المبيعات والوثائق.

الملفات الأساسية:
- `ui/widgets/sales/sales/daily_sales_dialog.py`
- `ui/widgets/sales/sales/daily_sales_ui.py`
- `ui/widgets/sales/sales/daily_sales_actions.py`
- `ui/widgets/sales/sales/payment_history_dialog.py`
- `ui/widgets/sales/sales/invoice_dialogs.py`

الهدف:
أن يرى المستخدم وثائق واضحة:
- صف `FACTURE` مستقل.
- صف `VERSEMENT` مستقل.
- دفعات `PAIEMENT_VERSEMENT` تظهر داخل تفاصيل versement فقط.
- `VERSEMENT_LIBRE` يظهر في هذه الواجهة ويمكن التخلي عنه/إلغاؤه/طباعة bon له حسب صلاحيات البرنامج.

المطلوب:
- أضف أو صحح مصدر البيانات ليعرض:
  - factures.
  - versements produit.
  - versements poids.
  - versements libres.
  - credit client في فلتر مستقل إن كانت الواجهة تعرضه.
- لا تعرض البيع الكامل كأنه versement.
- لا تعرض الدفعة الداخلية كصف وثيقة كبير إلا داخل history/details.
- زر `PDF Facture` يعمل فقط مع facture.
- زر `Bon de Versement` يعمل مع كل أنواع versement:
  - produit.
  - poids.
  - libre.
- عند فتح versement:
  - أظهر الرقم الكبير للversement.
  - أظهر الحالة.
  - أظهر مجموع المطلوب والمدفوع والمتبقي.
  - أظهر جدول paiements الداخلية.
  - أظهر زر إضافة paiement جديد إذا كان مفتوحا.
  - أظهر زر إنشاء facture إذا كان مكتمل الدفع ولم تنشأ facture بعد.
- أزل أي dialog يطلب رقم PDF أو رقم bon يدويا.

شروط القبول:
- `ui/widgets/sales/sales` تعرض `VERSEMENT_LIBRE`.
- يمكن طباعة Bon de Versement libre من نفس الواجهة.
- يمكن طباعة Bon de Versement produit/poids.
- Facture كاملة لا تملك Bon de Versement.
- Versement مكتمل لا يتحول بصمت إلى facture؛ يظهر إجراء واضح.
```

## Prompt 6: تصحيح واجهة تاريخ الدفعات

```text
راجع `ui/widgets/sales/sales/payment_history_dialog.py`.

الهدف:
هذه النافذة يجب أن تكون تاريخ paiements داخل versement، وليس تاريخا وهميا لفاتورة كاملة.

المطلوب:
- إذا فتحت على `FACTURE` كاملة مدفوعة مباشرة:
  - لا تعرض history versement وهمي.
  - اعرض فقط معلومات الدفع الخاصة بالفاتورة إن كان مطلوبا، بتسمية facture payment وليس versement.
- إذا فتحت على `VERSEMENT`:
  - اعرض كل `PAIEMENT_VERSEMENT`.
  - اجعل إضافة دفعة جديدة تمر عبر backend الخاص بإضافة paiement داخل نفس versement.
  - لا تنشئ versement جديدا عند إضافة دفعة داخلية.
- إذا اكتمل versement بعد الدفعة:
  - حدث الحالة إلى paid.
  - اعرض زر إنشاء facture إن لم تكن موجودة.
- إذا كان `VERSEMENT_LIBRE`:
  - اعرض history الإيداعات/الاستهلاكات.
  - لا تخلطه مع فاتورة.

شروط القبول:
- إضافة دفعة لversement موجود تزيد paid_amount في نفس versement.
- لا يظهر history versement لفاتورة مدفوعة بالكامل من البداية.
- الدفعة الأخيرة التي تكمل versement تبقى paiement داخلي ولا تتحول إلى facture.
```

## Prompt 7: تصحيح واجهة العميل والمحفظة

```text
راجع واجهات العميل والمحفظة.

الملفات الأساسية:
- `ui/widgets/payment/clients.py`
- `ui/widgets/partners/clients_tab.py`
- `ui/dialogs/customer_detail_dialog/_data_loader.py`
- `ui/dialogs/customer_detail_dialog/_ui_builder.py`
- `ui/dialogs/customer_detail_dialog/_print_handler.py`
- `ui/dialogs/customer_detail_dialog/dialogs.py`

الهدف:
أن يعرف المستخدم أموال العميل بوضوح:
- رصيد حر من `VERSEMENT_LIBRE`.
- versements مفتوحة.
- versements مكتملة.
- factures.
- credit client مستقل.

المطلوب:
- قسم الرصيد الحر يعرض فقط `VERSEMENT_LIBRE` المتاح.
- قسم versements يعرض:
  - produit.
  - poids.
  - libre عند الحاجة.
  - الحالة والمتبقي.
- عند فتح versement، اعرض paiements الداخلية.
- عند استعمال رصيد حر لشراء:
  - نقصه من المتاح.
  - أظهر reference إلى العملية التي استعملته.
- لا تعرض `PAIEMENT_VERSEMENT` كمال حر.
- لا تعرض `CREDIT_CLIENT` داخل versements العادية.
- دعم البحث بشكل منفصل:
  - رقم facture.
  - رقم versement.
  - رقم credit.

شروط القبول:
- المستخدم يستطيع معرفة الرصيد الحر المتاح بدون التباس.
- المستخدم يرى كل versements المفتوحة والمتبقية عليه.
- credit client يظهر بمسار مستقل.
```

## Prompt 8: تصحيح PDF والطباعة الحرارية

```text
راجع مولدات الطباعة.

الملفات الأساسية:
- `ui/tools/invoice_generator.py`
- `ui/tools/print_functions.py`
- `ui/dialogs/customer_detail_dialog/_print_handler.py`
- أي مولد PDF أو thermal receipt مرتبط بالمبيعات والدفعات.

الهدف:
كل وثيقة تطبع قالبها الصحيح:
- Facture تطبع كفاتورة.
- Versement يطبع Bon de Versement.
- Credit client يطبع قالبا مستقلا إن كان مدعوما.

المطلوب:
- Facture:
  - تطبع رقم facture فقط.
  - لا تطبع رقم versement إلا كمرجع ثانوي إذا كانت ناتجة عن versement مكتمل.
  - لا تطلب رقم يدوي.
- Bon de Versement:
  - يطبع رقم versement الكبير.
  - يطبع النوع: produit/poids/libre.
  - يطبع client.
  - يطبع total, paid, remaining.
  - يطبع جدول paiements الداخلية عند توفرها.
  - لversement produit: يذكر المنتج/الفاتورة الناتجة إن وجدت.
  - لversement poids: يذكر الوزن والعيار والسعر المرجعي.
  - لversement libre: يذكر الرصيد الحر والمتبقي.
- Credit:
  - لا يستعمل قالب versement العادي إلا إذا تغير اسمه ومضمونه بوضوح.
- أسماء الملفات:
  - `Facture_F-000001.pdf`
  - `Versement_V-000001.pdf`
  - `Credit_CC-000001.pdf`

شروط القبول:
- Facture كاملة لا تعرض `V` أو `Versement`.
- Bon de Versement يعمل لكل من produit/poids/libre.
- لا تظهر نافذة "ادخل رقم" عند إخراج PDF.
- الطباعة الحرارية تتبع نفس المعنى.
```

## Prompt 9: تصحيح الفلاتر والقراءة الموحدة

```text
راجع القراءة الموحدة والواجهات التي تجمع activity.

الملفات الأساسية:
- `database/sales_manager/sale_reader.py`
- `database/base/views_indexes.py`
- `database/base/archive_view_manager.py`
- `database/statistics_manager.py`
- `ui/tools/table_display_filter.py`
- `ui/widgets/sales/sales/daily_sales_dialog.py`

الهدف:
أن تكون الفلاتر والبحث مبنية على نوع الوثيقة الصحيح.

المطلوب:
- أضف/صحح document_type:
  - `FACTURE`
  - `VERSEMENT`
  - `PAIEMENT_VERSEMENT`
  - `CREDIT_CLIENT`
- أضف/صحح versement_type:
  - `PRODUIT`
  - `POIDS`
  - `LIBRE`
- الفلاتر:
  - factures.
  - versements ouverts.
  - versements payes.
  - versements libres.
  - credits.
- البحث:
  - رقم facture يرجع facture.
  - رقم versement يرجع versement.
  - رقم paiement داخلي لا يعرض كوثيقة كبيرة إلا إذا بحث المستخدم في تفاصيل versement.
  - رقم credit يرجع credit.

شروط القبول:
- لا يوجد صف واحد يعرض كfacture وversement في نفس الوقت.
- لا يدخل credit client في فلتر versements.
- الفواتير والversements لا تختلط في الترقيم أو البحث.
```

## Prompt 10: تصحيح الإلغاء والتخلي عن versement

```text
راجع مسارات الإلغاء والتصحيح والتخلي.

الملفات المحتملة:
- `database/sales_manager/sale_writer.py`
- `database/sales_manager/sale_payment_processor.py`
- `database/client_payment_manager.py`
- `ui/widgets/sales/sales/daily_sales_actions.py`
- `ui/widgets/sales/sales/payment_history_dialog.py`
- `ui/dialogs/customer_detail_dialog/*`

الهدف:
التخلي عن `VERSEMENT` أو إلغاؤه يجب أن يكون واضحا، ولا يخلق رصيد حر أو فاتورة بصمت.

المطلوب:
- إلغاء facture كاملة:
  - لا ينشئ versement libre تلقائيا.
  - مصير المال يكون واضحا: refund أو credit أو اختيار صريح.
- التخلي عن versement:
  - غيّر حالة versement إلى cancelled/abandoned.
  - لا تعيد استعمال رقمه.
  - لا تحذف paiements الداخلية.
  - حدد مصير المال المدفوع:
    - إرجاع نقدي.
    - تحويل إلى `VERSEMENT_LIBRE`.
    - إبقاء كcredit مستقل، إذا كان هذا مسموحا.
- حذف أو تصحيح paiement داخلي:
  - يحدث مجاميع versement.
  - لا يغير رقم versement.
  - لا يغير رقم facture.
- إذا كان versement قد تحول إلى facture:
  - لا تسمح بتحويله مرة ثانية.
  - الإلغاء يجب أن يراعي الرابط بينهما.

شروط القبول:
- التخلي عن versement لا يخلط بينه وبين facture.
- رقم versement يبقى محفوظا كتاريخ.
- لا ينشأ versement libre بصمت عند الإلغاء.
```

## Prompt 11: تصحيح الترجمات والنصوص

```text
راجع ملفات الترجمات والنصوص المباشرة في الواجهات.

الملفات الأساسية:
- `translations/fr.json`
- `translations/ar.json`
- الملفات التي تحتوي نصوصا مباشرة داخل `ui/widgets/sales/`
- الملفات التي تحتوي نصوصا مباشرة داخل `ui/dialogs/customer_detail_dialog/`

الهدف:
المستخدم لا يرى كلمة versement في سياق facture كاملة، ولا يرى facture في سياق تقسيط غير مكتمل.

المطلوب:
- أضف نصوصا واضحة:
  - `Facture payee`
  - `Versement`
  - `Versement produit`
  - `Versement poids`
  - `Versement libre`
  - `Paiement du versement`
  - `Versement complet`
  - `Creer facture`
  - `Credit client`
  - `Solde libre utilise`
- صحح النصوص التي تقول `facture partielle` إذا كان المقصود `versement`.
- لا تستعمل نفس الترجمة لكل أنواع الدفعات.
- لا تظهر كلمة `versement` في بيع كامل مباشر.

شروط القبول:
- POS, daily sales, customer wallet, PDF, thermal print تستعمل مصطلحات متسقة.
- النصوص تفرق بين الوثيقة الكبيرة والدفعة الداخلية.
```

## Prompt 12: اختبارات شاملة للسياسة الجديدة

```text
أضف أو عدل الاختبارات في الملفات المناسبة.

ملفات مقترحة:
- `test/test_versement_numbering_policy.py`
- `test/sales/test_processing.py`
- `test/sales/test_daily_activity.py`
- `test/sales/test_documents.py`
- `test/customers/test_print_and_corrections.py`
- `test/test_legacy_credit_acceptance.py`
- `test/pos/test_payment_logic.py`
- `test/pos/test_payment_dialogs.py`

الحالات المطلوبة:
- بيع كامل بالدينار فقط -> ينشئ `FACTURE` فقط.
- بيع كامل بعدة عملات -> ينشئ `FACTURE` فقط.
- دفع جزئي عند الشراء -> ينشئ `VERSEMENT` فقط ولا ينشئ `FACTURE`.
- أول مبلغ في versement يسجل كـ `PAIEMENT_VERSEMENT`.
- دفعة لاحقة لنفس العملية -> تضاف إلى نفس `VERSEMENT`.
- الدفعة الأخيرة التي تكمل versement -> تبقى `PAIEMENT_VERSEMENT`.
- بعد اكتمال versement -> يمكن إنشاء facture مستقلة مرتبطة به.
- facture وversement لهما عدادان منفصلان.
- versement produit يمكن طباعة bon له.
- versement poids يمكن طباعة bon له.
- versement libre يمكن طباعة bon له ويظهر كرصيد حر.
- استعمال versement libre في شراء ينقص الرصيد الحر.
- credit client له ترقيم مستقل ولا يظهر في فلاتر versement.
- لا توجد نافذة إدخال رقم يدوي في مسار PDF.

شروط القبول:
- الاختبارات تفشل على السلوك القديم المختلط.
- الاختبارات تنجح بعد تطبيق التصميم الجديد.
- لا تعتمد الاختبارات على قاعدة بيانات حقيقية خارج test support.
- لا تعيد الاختبارات ترقيم بيانات قديمة.
```

## Prompt 13: تحديث الوثائق بعد كل مرحلة

```text
بعد تنفيذ أي مرحلة، راجع:

- `docs/domains/versements/01-numbering-policy.md`
- `docs/domains/versements/02-ui-correction-plan.md`
- `docs/official/02-sales-and-versements.md`
- `docs/workflows/09-versement-implementation-prompts.md`

المطلوب:
- إذا تغير قرار تجاري، حدث policy أولا.
- إذا تغير ترتيب التنفيذ، حدث UI correction plan.
- إذا اكتشفت شاشة جديدة تحتاج تصحيحا، أضفها للخطة.
- إذا أصبح جزء من التصميم منفذا فعلا، غيّر حالته من تخطيط إلى تنفيذ أو منجز.
- لا تجعل docs تصف سلوكا غير موجود إلا إذا كان واضحا أنها "تصميم مطلوب".

شروط القبول:
- الوثائق تبقى مرجعا مختصرا وواضحا.
- المطور التالي لا يرجع إلى الفهم القديم الذي يعتبر كل دفعة صغيرة versement.
```

## ترتيب التنفيذ المقترح

1. ثبّت schema والنموذج: `VERSEMENT` كبير و`PAIEMENT_VERSEMENT` داخلي.
2. افصل ترقيم `FACTURE`, `VERSEMENT`, و`CREDIT_CLIENT`.
3. صحح managers حتى لا تنشئ facture عند بداية التقسيط.
4. صحح POS لإنشاء versement عند الدفع غير الكامل.
5. صحح إضافة الدفعات اللاحقة داخل نفس versement.
6. أضف إنشاء facture بعد اكتمال versement.
7. صحح `ui/widgets/sales/sales` لعرض factures وversements libres/produit/poids.
8. صحح واجهة العميل والمحفظة.
9. صحح PDF والطباعة الحرارية.
10. صحح الفلاتر والبحث والإحصائيات.
11. أضف الاختبارات الشاملة.
12. راجع الوثائق بعد كل مرحلة.
