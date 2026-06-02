# Prompts إضافة ميزة Credit في `ui/widgets/payment/clients.py`

هذه الوثيقة تحتوي prompts تنفيذ متسلسلة لإضافة ميزة `Client Credit` إلى شاشة
`Versements & Dettes` الموجودة في `ui/widgets/payment/clients.py`.

المقصود بـ `gredit` في الطلب هو `credit`: ديون العملاء، خصوصا ديون
`Credit Client 2026.xls` بعد نقلها إلى قاعدة البيانات. لا تجعل الميزة تعمل
على جهاز واحد فقط؛ أي تعديل في قاعدة البيانات أو الصلاحيات أو البيانات
الافتراضية يجب أن يمر عبر initializer/migrations/tests بحيث يعمل البرنامج من
أول تجهيز على جهاز جديد.

## الهدف النهائي

اجعل `ClientExcelTab` يعرض ويتعامل مع ديون العملاء القديمة والجديدة من داخل
البرنامج، مع الحفاظ على كل سلوك الكود الحالي:

- البحث بالعميل أو رقم الفاتورة أو رقم `VRS`.
- فلاتر حالة الدين.
- فلاتر نوع الوثيقة.
- فلتر التاريخ.
- lazy loading وpagination.
- منع تكرار الصفوف عند تداخل الصفحات.
- فتح تفاصيل العميل.
- فتح تاريخ دفعات الفاتورة.
- context menu.
- زر correction المقيد بالصلاحية.
- summary أعلى الجدول.

الميزة الجديدة يجب أن تضيف تمييزا واضحا للـ credit القديم/المستورد، دون كسر
الفواتير والـ versements الحالية.

## قواعد عامة لكل prompt

اتبع هذه القواعد في كل خطوة:

1. لا تعتمد على مسار محلي مثل `H:\githup\GoldShop` أو ملف Excel موجود على جهاز
   المطور.
2. لا تضف SQL يدوي يجب تشغيله خارج البرنامج. كل schema جديد يجب أن يكون داخل
   `database/base/tables.py` أو مسار initialization المعتمد.
3. يجب أن تعمل قاعدة بيانات جديدة من الصفر، وقاعدة بيانات موجودة قبل التعديل.
4. لا تحفظ بيانات Excel الحقيقية أو أسماء العملاء الحقيقية في git أو fixtures.
5. لا تكسر اختبارات `ClientExcelTabTests` الحالية في
   `test/customers/test_print_and_corrections.py`.
6. لا تجعل الديون القديمة تظهر كمبيعات يومية عادية في التقارير.
7. حافظ على أسماء المفاتيح التي تستعملها الواجهة حاليا:
   `NO`, `record_type`, `document_type`, `sale_id`, `payment_id`, `client_id`,
   `Nom`, `Dates`, `Objets`, `Poids`, `Prix`, `Vers`, `Disponible`,
   `Reste_DA`, `Reste_g`, `Etat`, `Observation`.
8. أي حقول جديدة يجب أن تكون اختيارية حتى تبقى الواجهة متوافقة مع النتائج
   القديمة.

## Prompt 01 - افهم شاشة العملاء الحالية قبل التعديل

```text
راجع `ui/widgets/payment/clients.py` قبل أي تعديل.

المطلوب:
1. ارسم خريطة مختصرة للكلاس `ClientExcelTab`:
   - state في `__init__`.
   - top filters.
   - date filters.
   - table columns الحالية وعددها 14.
   - `load_excel_data`.
   - `_document_key`.
   - `_append_data_to_table`.
   - `_update_loaded_summary`.
   - `_on_selection_changed`.
   - `_open_selected_sale_payments`.
   - `_open_selected_document`.
   - `_open_selected_client_details`.
   - `_show_context_menu`.
2. راجع `database/sales_manager/sale_reader.py`، خصوصا
   `get_excel_style_transactions_paginated`.
3. راجع اختبارات `ClientExcelTabTests` في
   `test/customers/test_print_and_corrections.py`.
4. لا تعدل أي ملف في هذه الخطوة. اكتب خلاصة بما يجب الحفاظ عليه.

معايير القبول:
- تعرف كل سلوك حالي يجب ألا ينكسر.
- تعرف شكل dict الذي تتوقعه الواجهة من `get_excel_style_transactions_paginated`.
- تعرف الاختبارات الحالية التي ستفشل إذا تغير contract الواجهة.
```

## Prompt 02 - جهز schema يعمل من أول تشغيل

```text
أضف دعم قاعدة البيانات المطلوب لتمييز ديون Credit القديمة والجديدة بطريقة
تعمل عند تجهيز البرنامج لأول مرة، وعند ترقية قاعدة موجودة.

الملفات المتوقعة:
- `database/base/tables.py`
- اختبارات schema في `test/data_layer/` أو أقرب ملف موجود.

المطلوب:
1. أضف أعمدة اختيارية إلى `Sales`:
   - `source_type` بقيم مثل `NORMAL`, `LEGACY_CLIENT_CREDIT`,
     `LEGACY_OPENING_BALANCE`.
   - `legacy_import_batch_id`.
   - `legacy_import_row_id`.
   - `legacy_source_ref`.
   - `legacy_description`.
   - `legacy_imported_at`.
2. اجعل `source_type` default إلى `NORMAL`.
3. أضف ALTER statements idempotent حسب نمط المشروع، بحيث لا تفشل على قاعدة
   موجودة.
4. أضف indexes مناسبة:
   - `(source_type, sale_date)`
   - `legacy_import_batch_id`
5. إذا كان المشروع يحتوي `LegacyImportBatches`، لا تكسره. أي توسيع له يجب أن
   يبقى متوافقا مع supplier legacy import الحالي.
6. لا تضف اعتمادا على ملف Excel أو بيانات جهاز محلي.

معايير القبول:
- قاعدة جديدة تنشئ الأعمدة تلقائيا.
- قاعدة قديمة تترقى بدون تدخل يدوي.
- default records الحالية تبقى `NORMAL`.
- اختبارات schema تؤكد وجود الأعمدة والفهارس.
- اختبارات supplier legacy الحالية لا تنكسر.

اختبارات مقترحة:
- فحص SQL الخاص بـ `Sales` يحتوي `source_type`.
- فحص ALTER الخاص بـ `Sales` يحتوي `legacy_source_ref`.
- فحص الفهارس الخاصة بالمصدر.
- تشغيل subset:
  `python -B -m unittest test.data_layer.test_backup_and_archive test.customers.test_print_and_corrections`
```

## Prompt 03 - وسع query contract بدون كسر الواجهة

```text
وسع `database/sales_manager/sale_reader.py` بحيث ترجع شاشة
`ClientExcelTab` معلومات credit legacy دون كسر المفاتيح القديمة.

المطلوب:
1. في `get_excel_style_transactions_paginated` أضف حقولا اختيارية لكل صف:
   - `source_type`
   - `is_legacy_credit`
   - `legacy_source_ref`
   - `legacy_import_batch_id`
   - `legacy_description`
2. صفوف `Sales` القديمة يجب أن تظهر كـ `document_type = 'FACTURE'` و
   `record_type = 'SALE'` حتى تعمل أزرار الفاتورة والدفعات الحالية.
3. لا تغيّر أسماء المفاتيح القديمة.
4. لا تجعل `source_type = 'LEGACY_CLIENT_CREDIT'` تختفي من شاشة الديون.
5. أضف فلتر اختياري جديد للـ source:
   - `source_filter="ALL"` افتراضيا.
   - `source_filter="NORMAL"`.
   - `source_filter="LEGACY_CLIENT_CREDIT"`.
6. إذا لم ترسل الواجهة `source_filter` يجب أن يبقى السلوك الحالي كما هو.
7. البحث يجب أن يشمل:
   - اسم العميل.
   - رقم الفاتورة.
   - رقم `VRS`.
   - `legacy_source_ref`.
   - `legacy_description`.
8. التاريخ يبقى مبنيا على `sale_date` للفواتير ووقت `VRS` للدفعات.

معايير القبول:
- اختبارات الواجهة الحالية تمر دون تعديل واسع.
- يمكن استدعاء الدالة بدون `source_filter`.
- يمكن استدعاؤها مع `source_filter="LEGACY_CLIENT_CREDIT"`.
- صف legacy يرجع نفس المفاتيح التي تحتاجها `ClientExcelTab`.
- الفواتير اليومية لا تحتاج أي حقول legacy.
```

## Prompt 04 - أضف فلتر Credit إلى `ClientExcelTab`

```text
عدل `ui/widgets/payment/clients.py` لإضافة فلتر مصدر/credit واضح دون كسر
الواجهة الحالية.

المطلوب:
1. أضف combo جديدا في top bar أو date bar باسم وظيفي مثل
   `self.combo_source`.
2. خياراته:
   - `Tous les crédits`
   - `Ventes normales`
   - `Crédit client ancien`
3. اربطه بـ `load_excel_data(reset=True)` مثل بقية الفلاتر.
4. في `load_excel_data` مرر قيمة جديدة إلى
   `get_excel_style_transactions_paginated`:
   - index 0 -> `ALL`
   - index 1 -> `NORMAL`
   - index 2 -> `LEGACY_CLIENT_CREDIT`
5. حافظ على reset الحالي:
   - `current_offset = 0`
   - `has_more_data = True`
   - `tbl.setRowCount(0)`
   - `loaded_documents = []`
   - `loaded_document_keys = set()`
6. لا تكسر lazy loading.
7. لا تكسر `_document_key`.

توافق مطلوب:
- إذا كان backend القديم لا يقبل `source_filter` مؤقتا، تعامل مع ذلك في نفس
  commit أو حدث backend أولا. لا تترك الواجهة تستدعي argument غير موجود.

اختبارات مطلوبة:
- اختبار أن `combo_source` يمرر `source_filter="LEGACY_CLIENT_CREDIT"`.
- اختبار أن reset يمسح الصفوف القديمة والمفاتيح القديمة.
- اختبار أن lazy loading يمرر نفس `source_filter` في الصفحات التالية.
```

## Prompt 05 - أظهر Credit Legacy في الجدول بدون كسر الأعمدة

```text
عدل `_append_data_to_table` في `ui/widgets/payment/clients.py` لتمييز صفوف
credit legacy بصريا ومعلوماتيا مع الحفاظ على 14 عمودا الحالية، إلا إذا قررت
زيادة الأعمدة مع تحديث كل الاختبارات.

المطلوب المفضل دون زيادة أعمدة:
1. إذا كان `t.get("is_legacy_credit")` أو
   `t.get("source_type") == "LEGACY_CLIENT_CREDIT"`:
   - اجعل `type_text = "Crédit ancien"` أو أضف سطرا ثانيا تحت `Facture`.
   - لوّن nature بلون مختلف عن الفاتورة اليومية، لكن لا تستعمل لون إنذار أحمر
     إلا للدين فعلا.
   - أضف prefix واضح في `Observation` مثل `Ancien Excel`.
   - إذا وجد `legacy_source_ref` اعرضه في observation.
2. لا تغير منطق:
   - `ROLE_CLIENT_ID`
   - `ROLE_SALE_ID`
   - `ROLE_PAYMENT_ID`
   - `ROLE_RECORD_TYPE`
3. صف legacy credit يجب أن يبقى قابلا لفتح `PaymentHistoryDialog` إذا عنده
   `sale_id`.
4. صف legacy credit يجب أن يفتح تفاصيل العميل عند double click إذا لم يكن له
   `sale_id`.
5. لا تغير الحسابات الرقمية:
   - `Poids`
   - `Prix`
   - `Vers`
   - `Disponible`
   - `Reste_DA`
   - `Reste_g`
6. تعامل مع القيم الناقصة بأمان، خصوصا:
   - `None`
   - string فارغ
   - أرقام Decimal
   - تواريخ string أو datetime

اختبارات مطلوبة:
- صف legacy يظهر nature خاص.
- observation يحتوي `Ancien Excel` عندما يكون legacy.
- ألوان/فونت لا تسبب exception في Qt test.
- فتح payment history يعمل لصف legacy له `sale_id`.
- فتح تفاصيل العميل يعمل لصف legacy بلا `sale_id`.
```

## Prompt 06 - حدث الملخص أعلى الجدول

```text
عدل `_update_loaded_summary` بحيث يظل يعرض ملخصه الحالي ويضيف أرقام credit
القديم.

السلوك الحالي يجب أن يبقى:
- عدد documents.
- عدد factures.
- عدد versements.
- المتاح الحر.
- دين الفواتير.

أضف:
- عدد `Crédit ancien`.
- مجموع دين `Crédit ancien` المفتوح بالـ DA.
- مجموع وزن `Crédit ancien` المفتوح إن وجد.

قواعد:
1. لا تعد صف legacy مرتين إذا ظهر كفاتورة وظهر له versement. اعتمد على
   `document_type == 'FACTURE'` للمجاميع الخاصة بالدين.
2. لا تحتسب `VERSEMENT` كدين legacy.
3. إذا لا توجد صفوف legacy، لا تجعل النص مزدحما بشكل غير ضروري. يمكن عرض
   `Crédit ancien : 0` أو إخفاؤه حسب نمط الشاشة، لكن الاختبار يجب أن يثبت
   القرار.
4. لا تكسر النصوص التي تختبرها الاختبارات الحالية مثل `Factures : 1` و
   `Versements : 2`.

اختبارات مطلوبة:
- الملخص الحالي ما زال يحتوي factures/versements/available.
- عند وجود legacy، يظهر count ومجموع الدين.
- عند pagination لا يتضاعف مجموع legacy بسبب duplicate rows.
```

## Prompt 07 - أضف actions آمنة للـ Credit

```text
وسع context menu والأزرار في `ClientExcelTab` لدعم credit legacy دون كسر
المسارات الحالية.

المطلوب:
1. إذا كان الصف legacy وله `sale_id`:
   - `Voir facture et versements` يبقى متاحا.
   - أضف action اختيارية: `Voir origine crédit` تعرض batch/source info.
2. إذا كان الصف legacy وليس له `sale_id`:
   - لا تفتح PaymentHistoryDialog.
   - افتح تفاصيل العميل.
   - أظهر رسالة واضحة إذا حاول المستخدم فتح facture payments.
3. correction admin:
   - لا تسمح بتصحيح legacy credit بنفس حوار التصحيح اليومي إلا إذا كان ذلك
     مصمما ومختبرا.
   - إذا بقي التصحيح ممنوعا، اعرض رسالة أن credit legacy يصحح عبر reversal أو
     migration correction.
4. لا تحذف أي credit legacy من الواجهة مباشرة.
5. أي action يحتاج صلاحية جديدة يجب أن يستعمل permission موجود أو يضيف permission
   عبر catalog/profile بطريقة تعمل على أول تجهيز.

اختبارات مطلوبة:
- context menu لا يعرض correction لlegacy إذا كان ممنوعا.
- فتح source info لا يفشل عند نقص batch.
- رسالة واضحة عند صف legacy غير مربوط بفاتورة.
```

## Prompt 08 - اجعل الميزة تعمل على تجهيز أول مرة

```text
راجع كل تغييرات feature credit وتأكد أنها لا تعتمد على قاعدة بيانات جهاز
المطور.

المطلوب:
1. أي أعمدة جديدة موجودة في `CREATE TABLE` وفي `ALTER TABLE`.
2. أي permission جديدة موجودة في `permissions_catalog.py` و
   `permission_profiles.py` أو المسار المعتمد في المشروع.
3. أي translation/key جديد موجود في `translations/ar.json` و
   `translations/fr.json` إذا استخدمت نظام الترجمة.
4. أي import جديد موجود في `requirements.txt` فقط إذا كان ضروريا فعلا.
5. لا توجد paths مطلقة.
6. لا توجد قراءة مباشرة من `exel/Credit Client 2026.xls` داخل UI.
7. شاشة `ClientExcelTab` تعمل حتى لو لم توجد أي بيانات legacy.
8. شاشة `ClientExcelTab` تعمل على قاعدة فارغة فيها فقط seed الأساسي.

اختبارات مطلوبة:
- init DB أو schema tests على قاعدة جديدة/mock SQL.
- `ClientExcelTab` مع backend يرجع `[]`.
- `ClientExcelTab` مع rows قديمة بدون حقول legacy.
- `ClientExcelTab` مع rows legacy.
- tests تثبت أن argument الجديد له default ولا يكسر API/web إن وجدت.
```

## Prompt 09 - اختبارات شاملة قبل الإغلاق

```text
أضف أو حدث الاختبارات ثم شغل subset مناسب.

اختبارات مطلوبة كحد أدنى:
1. `test/customers/test_print_and_corrections.py`
   - filters تمرر `source_filter`.
   - legacy row يظهر كـ credit.
   - summary يحسب legacy.
   - selection/opening behavior يعمل.
   - pagination لا يكرر legacy.
2. `test/data_layer/...`
   - schema يحتوي source fields.
   - query reader يرجع legacy fields.
   - source_filter يعمل.
3. إذا web API يعرض `/sales`:
   - أضف support لـ source filter أو أبقه default بدون كسر.
4. إذا permissions أضيفت:
   - security tests تثبت وجودها في catalog/profile.

أوامر مقترحة:
`python -B -m unittest test.customers.test_print_and_corrections`

`python -B -m unittest test.application.test_web_api test.data_layer.test_backup_and_archive`

`python -B -m unittest test.application.test_security_and_permissions`

معايير القبول:
- كل الاختبارات الجديدة تمر.
- الاختبارات الحالية المتعلقة بـ `ClientExcelTab` تمر.
- لا يوجد تعديل في ملفات Excel الحقيقية.
- لا توجد بيانات شخصية في fixtures.
- لا توجد تغييرات غير مرتبطة في commit.
```

## Prompt 10 - تعريف Done النهائي

```text
اعتبر ميزة Client Credit في `ui/widgets/payment/clients.py` مكتملة فقط إذا:

1. تعمل شاشة `Versements & Dettes` كما كانت قبل التعديل.
2. يظهر credit legacy بتمييز واضح.
3. يمكن فلترة credit legacy وحده.
4. يمكن البحث عنه باسم العميل أو مرجع legacy أو رقم الفاتورة.
5. يمكن فتح تفاصيل العميل منه.
6. يمكن فتح دفعاته إذا كان مربوطا بـ `sale_id`.
7. الملخص يحسبه دون تكرار.
8. قاعدة جديدة من الصفر تحتوي كل الأعمدة والصلاحيات اللازمة.
9. قاعدة موجودة تترقى دون SQL يدوي.
10. تقارير المبيعات اليومية لا تعد credit legacy كمبيعات عادية.
11. الاختبارات تغطي old rows وlegacy rows وempty DB.
12. لا يعتمد التنفيذ على جهاز المطور أو ملف Excel محلي.

الـ commit المقترح:
`feat(clients): show legacy credit in client payment register`
```

## ملاحظات تصميمية مهمة

- اسم الكلاس الحالي `ClientExcelTab` لا يعني أنه يقرأ Excel. هو شاشة register
  مسطحة تشبه Excel. لا تجعلها تقرأ ملف Excel مباشرة.
- مكان قراءة Excel واستيراده يجب أن يبقى في import/staging managers، وليس في
  `ui/widgets/payment/clients.py`.
- `ClientExcelTab` يجب أن يقرأ من قاعدة البيانات فقط عبر
  `manager.sales.get_excel_style_transactions_paginated`.
- إن احتجت لدعم `Credit Client 2026.xls` كاملا، ابدأ من
  `docs/workflows/03-credit-client-2026-coverage-plan.md` ثم طبق هذه الوثيقة لجزء الواجهة.
