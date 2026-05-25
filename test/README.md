# اختبارات GoldShop

هذا المجلد يحتوي على حزمة اختبارات التطبيق الآلية المبنية على `unittest`.
تم تنظيم الملفات حسب المجال الوظيفي بدلا من وضعها كلها في الجذر.
آخر تحديث لهذه الوثيقة: **2026-05-25**.

## التشغيل السريع

لتشغيل الحزمة المعتادة الآمنة:

```powershell
python -m unittest discover -s test -t .
```

استخدام `-t .` يجعل الوحدات تحمل بأسمائها الكاملة مثل
`test.sales.test_processing` ويحافظ على وضوح الاستيرادات المشتركة من
`test.support`.

## النتيجة الحالية

تم التحقق بالأمر أعلاه بعد إعادة التنظيم:

| المؤشر | القيمة |
| --- | ---: |
| ملفات الاختبار `test_*.py` | 49 |
| حالات الاختبار المكتشفة | 865 |
| الحالات الناجحة المنفذة | 845 |
| الحالات المتجاوزة `skipped` | 20 |
| حالات الفشل | 0 |
| الأخطاء | 0 |
| النتيجة | `OK (skipped=20)` |

الاختبارات المتجاوزة افتراضيا هي اختبارات قاعدة البيانات الحقيقية التي تتطلب
تشغيلا صريحا عبر `GOLDSHOP_RUN_LIVE_DB_TESTS=1`.

## بنية المجلدات

| المجلد | المسؤولية | ملفات الاختبار |
| --- | --- | --- |
| `application/` | التهيئة، الشبكة، الأمان، API، DuckDNS والتشغيل والطباعة | `test_config_network_security.py`, `test_duckdns_updater.py`, `test_facades_and_logging.py`, `test_runtime_and_printing.py`, `test_security_and_permissions.py`, `test_web_api.py` |
| `customers/` | العملاء، الدفعات، مستندات العميل وحوارات الجلسة | `test_clients_and_payments.py`, `test_print_and_corrections.py`, `test_session_dialogs.py` |
| `data_layer/` | النسخ الاحتياطي، المراجع، المستخدمون واختبارات MySQL الحقيقية | `test_backup_and_archive.py`, `test_live_committed_workflows.py`, `test_live_integration.py`, `test_reference_services.py`, `test_users_and_sessions.py` |
| `finance/` | الخزينة، البيانات المالية الأساسية، الحوارات والتقارير المالية | `test_dialogs.py`, `test_operations_and_reports.py`, `test_treasury_and_master_data.py`, `test_ui.py`, `test_utilities.py` |
| `inventory/` | المنتج، المخزون، التسعير وكتابة البيع المرتبطة بالمخزون | `test_form.py`, `test_price_update_dialog.py`, `test_product_dialogs.py`, `test_sale_writer.py`, `test_tabs_and_listing.py` |
| `pos/` | نقطة البيع، تحميل المخزون، الدفع والجلسات | `test_inventory_loader.py`, `test_payment_dialogs.py`, `test_payment_logic.py`, `test_views_and_sessions.py` |
| `reports/` | واجهات التقارير والإحصاءات | `test_history_ui.py`, `test_statistics.py` |
| `sales/` | البيع، الفاتورة، `versement`، نشاط المبيعات وحواراتها | `test_audit_deposits_and_sale_items.py`, `test_daily_activity.py`, `test_database_workflows.py`, `test_documents.py`, `test_processing.py`, `test_views_and_dialogs.py` |
| `suppliers/` | الموردون، الشركاء والخدمات | `test_database_workflows.py`, `test_dialogs.py`, `test_manager.py`, `test_partners_view.py`, `test_services_ui.py` |
| `interface/` | أدوات الواجهة العامة، الإعدادات والطباعة ولوحات الإدخال | `test_auxiliary_dialogs_and_tools.py`, `test_label_printing.py`, `test_managers_and_helpers.py`, `test_master_data.py`, `test_settings.py`, `test_tools_dashboard.py`, `test_virtual_keyboard.py`, `test_virtual_numpad.py` |

بقي الملف `support.py` في جذر `test/` لأنه يوفر doubles ومساعدات مشتركة
لعدة مجالات. أسماء `data_layer` و`interface` مقصودة حتى لا تحجب حزمتَي
الإنتاج `database` و`ui` أثناء اكتشاف الاختبارات.

## التغطية الوظيفية

| المجال | ما تتم تغطيته |
| --- | --- |
| المبيعات والفواتير والـ Versements | إنشاء وقراءة البيع، الدفعات والعربون، ترقيم `facture` و`VRS`، PDF، الطباعة الحرارية وقائمة المبيعات |
| نقطة البيع POS | المخزون والباركود، السلة والخصم، الدفع المتعدد والمحفظة، تحويل وزن الذهب والجلسة |
| العملاء والصندوق | العملاء، الرصيد والدفعات، `versement` الحر، شاشة التفاصيل، تصحيح البيع المدقق، حذف الدفعات المرتبطة بالصندوق وإغلاق الصندوق |
| المالية والخزينة | حركات الصندوق، المعادن الفيزيائية، التحويلات، المصروفات وواجهات الخزينة |
| المخزون والبيانات المرجعية | إضافة وتعديل وحجز المنتجات، التسعير، التصنيفات والمعادن والعملات والمواقع |
| الموردون والخدمات | أرصدة الموردين وتسوياتهم، الإصلاحات والحرفيون وواجهات الشركاء |
| التطبيق والأمان | الصلاحيات، الإعدادات، API، الشبكة، DuckDNS، التهيئة والطباعة |
| التخزين والتكامل | النسخ والاستعادة والأرشيف واختبارات قاعدة البيانات الحقيقية |

التغطية أعلاه وصف وظيفي للمسارات المختبرة. لا توجد حاليا نسبة
line/branch coverage محسوبة لأن حزمة `coverage.py` غير مثبتة في بيئة
التشغيل الحالية.

تمت إضافة حالات حماية خاصة لمسار `Versements & Dettes`: حذف الدفعة لا
ينشئ حركة `REFUND` إلا إذا كانت هناك حركة صندوق مرتبطة بها، وحذف دفعة
مستهلكة من versement يعيد الرصيد إلى مصدره، وإلغاء بيع ممول جزئيا من رصيد
سابق لا يحول إلى versement حر إلا الجزء النقدي المباشر. أما دفعة البيع
النقدية غير المرتبطة بحركة صندوق محددة، فيُرفض حذفها بدلا من تخمين حركة
نقدية قد تكون خاطئة.
للبيانات القديمة غير المرتبطة، يستطيع مستخدم مخول بـ
`act_sale_correction` أو `Admin` تنفيذ تسوية إدارية من شاشة تفاصيل العميل:
يحدد صندوق إرجاع نشطا ويدخل سببا إلزاميا، ثم تسجل حركة `REFUND` سالبة وسجل
`SystemLogs` وتحذف الدفعة وتحدث الفاتورة ضمن transaction واحدة. لا تربط
هذه العملية تلقائيا بحركة تاريخية محتملة.
وتوجد الآن اختبارات MySQL فعلية لهذه التسوية تنشئ سجلات بيع قديمة معلمة
دون حركة صندوق مرتبطة، وتثبت الرفض الآمن والحذف الإداري المدقق ورفض
الصلاحية أو الصندوق غير النشط، إضافة إلى `rollback` عند فشل كتابة
`MoneyTransactions` أو `SystemLogs` وبقاء الدفعات الأخرى في الفاتورة.

واجهة التصحيح الإداري تغطي الآن رفض القيم غير المنتهية مثل `NaN` و`Infinity` وفشل تحميل
الفاتورة، وتفرض إدخال سبب للتصحيح. كما تختبر إعادة حساب الحالة في طبقة
البيانات، والتحقق المقفول من المنتج البديل، ورفض الاستبدال المبهم في
الفواتير متعددة المنتجات، وتسجيل الأثر في `SystemLogs` و`ProductHistory`.
وعند تخفيض المبلغ المدفوع، يسجل التصحيح كحركة صندوق مدققة دون إنشاء
`versement` سالب في `ClientPayments`.
كما تتحقق طبقة البيانات من مستخدم الجلسة الفعلي ومن صلاحية
`act_sale_correction` أو دور `Admin` قبل الوصول إلى الفاتورة، وترفض
المستخدم المجهول أو المعطل أو غير المخول حتى لو أرسلت الواجهة `user_id`
مختلفا.

الإيداع الحر بالدينار عند اختيار تسجيل الصندوق ينشئ `VersementOperations`
و`ClientPayments` و`MoneyTransactions` ضمن transaction واحدة. تغطي
الاختبارات rollback عند فشل حركة الصندوق أو تعذر إنشاء رقم `VRS`، حتى لا
يظهر رصيد متاح للعميل دون قبض مالي مقابل له.

السحب بالدينار من عدة `versements` أو من رصيد الأمانات يعاد التحقق منه
تحت القفل ويسجل `WALLET_USE` وخروج الصندوق ضمن transaction واحدة. تغطي
الاختبارات فشل حركة الصندوق وتغير الرصيد ورفض سحب رصيد عميل آخر، كما تؤكد
أن حركة الخروج تسجل بمبلغ سالب حتى تخفض رصيد الصندوق فعليا.

أمانات العملات الأخرى تنشئ حركة `ClientWalletTransactions` وحركة
`MoneyTransactions` الاختيارية ضمن transaction واحدة أيضا. يعاد التحقق
من الرصيد قبل السحب، ولا تعتبر دفعات تسوية الدين أمانة قابلة للسحب، كما
تسجل حركة خروج العملة بمبلغ سالب.

## قاعدة البيانات الحقيقية

لتشغيل اختبارات MySQL الإضافية:

```powershell
$env:GOLDSHOP_RUN_LIVE_DB_TESTS = "1"
python -m unittest discover -s test -t .
```

`data_layer/test_live_integration.py` يعيد العمليات الكتابية عبر rollback.
أما `data_layer/test_live_committed_workflows.py` فيثبت العمليات فعليا ثم
يحذف سجلات الاختبار المعلمة، وقد تتقدم قيم `AUTO_INCREMENT`. ويتضمن الملف
اختبارات `LiveLegacyPaymentRegularizationTests` لتسوية دفعات البيع القديمة؛
لا تُحذف في التنظيف إلا السجلات ذات العلامة الخاصة بكل اختبار.

آخر تشغيل فعلي مع `GOLDSHOP_RUN_LIVE_DB_TESTS=1` في **2026-05-25**:

| المؤشر | القيمة |
| --- | ---: |
| حالات الاختبار المنفذة | 865 |
| الحالات الناجحة | 865 |
| الحالات المتجاوزة | 0 |
| النتيجة | `OK` |

## قياس نسبة تغطية الأسطر

بعد تثبيت `coverage.py` في بيئة التطوير:

```powershell
python -m coverage run -m unittest discover -s test -t .
python -m coverage report -m
python -m coverage html
```

عند إنشاء التقرير، ينبغي تحديث جدول النتيجة أعلاه وإضافة نسبة `TOTAL`
الفعلية.
