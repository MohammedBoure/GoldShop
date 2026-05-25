# اختبارات GoldShop

هذا المجلد يحتوي على حزمة اختبارات التطبيق الآلية المبنية على `unittest`.
آخر تحديث لهذه الوثيقة: **2026-05-25**.

## النتيجة الحالية

تم التحقق بالأمر:

```powershell
python -m unittest discover -s tests
```

| المؤشر | القيمة |
| --- | ---: |
| ملفات الاختبار `test_*.py` | 49 |
| حالات الاختبار المكتشفة | 806 |
| الحالات الناجحة المنفذة | 792 |
| الحالات المتجاوزة `skipped` | 14 |
| حالات الفشل | 0 |
| الأخطاء | 0 |
| النتيجة | `OK (skipped=14)` |

الاختبارات المتجاوزة افتراضيا هي اختبارات قاعدة البيانات الحقيقية التي تتطلب
تشغيلا صريحا عبر `GOLDSHOP_RUN_LIVE_DB_TESTS=1`.

## التغطية الحالية

التغطية هنا موصوفة بحسب الوظائف والمسارات المختبرة. **لا توجد حاليا نسبة
line/branch coverage محسوبة** لأن حزمة `coverage.py` غير مثبتة في بيئة
التشغيل الحالية (`python -m coverage --version` يرجع
`No module named coverage`).

| المجال | ما تتم تغطيته | ملفات الاختبار |
| --- | --- | --- |
| المبيعات والفواتير والـ Versements | إنشاء/قراءة البيع، الدفعات والعربون، ترقيم `facture` و`VRS`، PDF والطباعة الحرارية، طباعة مستندات العميل، قائمة المبيعات ونوافذ التفاصيل | `test_sales_processing.py`, `test_database_sales_extended.py`, `test_invoice_documents.py`, `test_daily_sales_activity.py`, `test_sales_views_and_dialogs.py`, `test_customer_print_and_correction_workflows.py` |
| نقطة البيع POS | المخزون والباركود، السلة والخصم، الدفع المتعدد والمحفظة، تحويل وزن الذهب، الجلسة وواجهات POS، الدفعة التاريخية | `test_pos_inventory_loader.py`, `test_pos_payment_logic.py`, `test_payment_dialog_workflows.py`, `test_pos_views_and_session_workflows.py` |
| العملاء والدفعات والصندوق | العملاء، الرصيد والدفعات، `versement` الحر، شاشة التفاصيل وسجل الوثائق وتصحيح البيع، التدقيق وإغلاق الصندوق والمستخدمين والجلسات | `test_clients_and_payments.py`, `test_customer_session_dialog_workflows.py`, `test_customer_print_and_correction_workflows.py`, `test_operations_and_reports.py`, `test_database_users_sessions_extended.py` |
| المالية والخزينة | حركات الصندوق، المعادن الفيزيائية، التحويلات، مصروفات، واجهات الخزينة وحواراتها | `test_master_data_and_treasury.py`, `test_financial_utilities.py`, `test_managers_and_ui_helpers.py`, `test_finance_ui_logic.py`, `test_finance_dialog_workflows.py` |
| المخزون والبيانات المرجعية | إضافة وتعديل وحجز المنتجات، التسعير، قائمة المخزون وفلاترها، نموذج الدفعات وجدول الجلسة، حوارات اختيار المرجع وتحديث هامش الوزن، التصنيفات والمعادن والعملات والمواقع والملاحظات | `test_inventory_and_sale_writer_extended.py`, `test_inventory_form_logic.py`, `test_inventory_tabs_and_listing_workflows.py`, `test_auxiliary_dialogs_and_tools_workflows.py`, `test_product_dialog_workflows.py`, `test_price_update_dialog_logic.py`, `test_master_data_ui_workflows.py`, `test_database_services_reference_extended.py` |
| الموردون والخدمات | أرصدة الموردين وتسوياتهم، واجهات وحوارات المورد، الإصلاحات والحرفيون | `test_supplier_manager.py`, `test_database_supplier_extended.py`, `test_supplier_dialog_workflows.py`, `test_partners_view_logic.py`, `test_services_ui_logic.py` |
| التقارير والتاريخ والإحصاءات | التقارير، سجل المبيعات والجلسات، الإنجازات، الإحصاءات والسجلات | `test_history_reports_ui_workflows.py`, `test_statistics_manager.py`, `test_audit_deposits_and_sale_items.py` |
| الإعدادات والأمان والتطبيق | إعدادات UI والطابعات وDuckDNS، الصلاحيات والأمان، API والتهيئة والتشغيل والطباعة | `test_settings_ui_workflows.py`, `test_duckdns_updater.py`, `test_security_and_permissions.py`, `test_root_config_network_security.py`, `test_root_web_api.py`, `test_root_runtime_and_printing.py`, `test_facades_and_logging.py` |
| أدوات الواجهة | الآلة الحاسبة ولوحة المعلومات وسوق العملات وحاسبة الزكاة ومرشحات الإدخال والتمرير اللمسي ولوحة المفاتيح الرقمية والافتراضية وطباعة الملصقات | `test_ui_tools_dashboard_logic.py`, `test_auxiliary_dialogs_and_tools_workflows.py`, `test_virtual_keyboard_logic.py`, `test_virtual_numpad_logic.py`, `test_label_printing_logic.py` |
| النسخ الاحتياطي وبنية قاعدة البيانات | تصدير واستعادة CSV/ZIP، عرض الأرشيف، إنشاء الاتصال وإعداداته، فهارس المخزون وعامل النسخ التلقائي | `test_database_backup_archive_workflows.py`, `test_master_data_and_treasury.py` |
| تكامل قاعدة البيانات الحقيقي | قراءة وكتابة rollback وتدفقات commit على MySQL المضبوطة محليا | `test_database_live_integration.py`, `test_database_live_committed_workflows.py` |

## جميع ملفات الاختبار

```text
test_audit_deposits_and_sale_items.py
test_auxiliary_dialogs_and_tools_workflows.py
test_clients_and_payments.py
test_customer_print_and_correction_workflows.py
test_customer_session_dialog_workflows.py
test_daily_sales_activity.py
test_database_backup_archive_workflows.py
test_database_live_committed_workflows.py
test_database_live_integration.py
test_database_sales_extended.py
test_database_services_reference_extended.py
test_database_supplier_extended.py
test_database_users_sessions_extended.py
test_duckdns_updater.py
test_facades_and_logging.py
test_finance_dialog_workflows.py
test_finance_ui_logic.py
test_financial_utilities.py
test_history_reports_ui_workflows.py
test_inventory_and_sale_writer_extended.py
test_inventory_form_logic.py
test_inventory_tabs_and_listing_workflows.py
test_invoice_documents.py
test_label_printing_logic.py
test_managers_and_ui_helpers.py
test_master_data_and_treasury.py
test_master_data_ui_workflows.py
test_operations_and_reports.py
test_partners_view_logic.py
test_payment_dialog_workflows.py
test_pos_inventory_loader.py
test_pos_payment_logic.py
test_pos_views_and_session_workflows.py
test_price_update_dialog_logic.py
test_product_dialog_workflows.py
test_root_config_network_security.py
test_root_runtime_and_printing.py
test_root_web_api.py
test_sales_processing.py
test_sales_views_and_dialogs.py
test_security_and_permissions.py
test_services_ui_logic.py
test_settings_ui_workflows.py
test_statistics_manager.py
test_supplier_dialog_workflows.py
test_supplier_manager.py
test_ui_tools_dashboard_logic.py
test_virtual_keyboard_logic.py
test_virtual_numpad_logic.py
```

## تشغيل الاختبارات

لتشغيل الحزمة المعتادة الآمنة:

```powershell
python -m unittest discover -s tests
```

لتشغيل اختبارات MySQL الحقيقية الإضافية:

```powershell
$env:GOLDSHOP_RUN_LIVE_DB_TESTS = "1"
python -m unittest discover -s tests
```

`test_database_live_integration.py` يعيد العمليات الكتابية عبر rollback.
أما `test_database_live_committed_workflows.py` فيثبت العمليات فعليا ثم يحذف
سجلات الاختبار المعلمة؛ وقد تتقدم قيم `AUTO_INCREMENT`.

## قياس نسبة تغطية الأسطر

بعد تثبيت `coverage.py` في بيئة التطوير، يمكن إنشاء تقرير رقمي رسمي:

```powershell
python -m coverage run -m unittest discover -s tests
python -m coverage report -m
python -m coverage html
```

عند إنشاء التقرير، ينبغي تحديث جدول النتيجة أعلاه وإضافة نسبة
`TOTAL` الفعلية بدلا من تقديرها.
