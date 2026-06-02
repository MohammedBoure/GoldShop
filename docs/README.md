# وثائق GoldShop

هذا المجلد هو المرجع التشغيلي والتقني لتطبيق GoldShop. توثق الملفات
السلوك الموجود في الكود، وتفصل بين الوظائف المنفذة والتصاميم المطلوبة قبل
التشغيل التجاري. آخر تحديث لتصميم `VERSEMENT` المطلوب: **2026-06-01**.

## مسار القراءة

| القارئ | ابدأ من | ثم اقرأ |
| --- | --- | --- |
| مستخدم المحل | [دليل المستخدم](user-guide.md) | [المبيعات والدفعات](sales-and-versements.md) |
| مسؤول التثبيت | [التثبيت والإعداد](installation-and-configuration.md) | [النسخ والتشغيل](backup-and-operations.md) |
| مسؤول الوصول والصلاحيات | [الويب والأمان](web-api-and-security.md)، [المستخدمون والصلاحيات](permissions-and-users.md) | [جاهزية الإنتاج](production-readiness.md) |
| مطور | [المعمارية](architecture.md) | [نموذج البيانات](data-model.md)، [التطوير والاختبارات](development-and-testing.md) |

## الفهرس

| الملف | الهدف |
| --- | --- |
| [installation-and-configuration.md](installation-and-configuration.md) | تثبيت البيئة، إعداد MySQL، `config.json`، الطابعات وبناء الإصدار التنفيذي |
| [user-guide.md](user-guide.md) | شرح أقسام الواجهة وسير العمل اليومي في المحل |
| [sales-and-versements.md](sales-and-versements.md) | التصميم المطلوب لفصل `FACTURE` عن عملية `VERSEMENT` ودفعاتها الداخلية |
| [versement-numbering-policy.md](versement-numbering-policy.md) | السياسة الجديدة المطلوبة لترقيم `FACTURE` و`VERSEMENT` كسلاسل مستقلة |
| [versement-ui-correction-plan.md](versement-ui-correction-plan.md) | خطة الواجهات المطلوبة لعرض `FACTURE`, `VERSEMENT`, و`PAIEMENT_VERSEMENT` بدون خلط |
| [excel-complete-replacement-prompts.md](excel-complete-replacement-prompts.md) | Prompts وخطة قبول لجعل GoldShop بديلا كاملا لكل ملفات Excel داخل `exel/` |
| [excel-full-coverage-gaps.md](excel-full-coverage-gaps.md) | Gap matrix عملي يحدد النواقص الدقيقة في قاعدة البيانات والواجهات والتقارير قبل إعلان تغطية Excel بالكامل |
| [credit-client-2026-coverage-plan.md](credit-client-2026-coverage-plan.md) | خطة إضافة تغطية كاملة لملف `Credit Client 2026.xls`: قاعدة البيانات، الاستيراد، المطابقة، الواجهة، التقارير والقطع عن Excel |
| [touch-ux-completion-prompts.md](touch-ux-completion-prompts.md) | Prompts لإكمال تجربة البرنامج على شاشة لمس مع حوارات كبيرة وكيبورد/نمباد داخل الحوارات |
| [touch-dialog-gap-inventory.md](touch-dialog-gap-inventory.md) | طريقة جرد حوارات الواجهة وتصنيف نواقص الكيبورد/النمباد/التمرير والتأكيدات لشاشة اللمس |
| [touch-design-system.md](touch-design-system.md) | ثوابت ودوال تصميم موحدة لأزرار وحقول وجداول شاشة اللمس |
| [touch-dialog-foundation.md](touch-dialog-foundation.md) | قاعدة `TouchDialogMixin` للكيبورد والنمباد والfooter وتتبع الإغلاق في الحوارات |
| [touch-auth-workflow.md](touch-auth-workflow.md) | تجربة تسجيل الدخول وتبديل الحسابات على شاشة لمس وحالات الحساب المحفوظ |
| [touch-pos-workflow.md](touch-pos-workflow.md) | تجربة نقطة البيع على شاشة لمس وأزرار السلة والخصم والدفع |
| [touch-clients-versements.md](touch-clients-versements.md) | تجربة العملاء والدفعات والرصيد المتاح من شاشة لمس |
| [touch-inventory-product-entry.md](touch-inventory-product-entry.md) | Touch-first inventory product entry, numpad buttons, supplier receipt confirmation, and after-save options |
| [touch-supplier-ledger.md](touch-supplier-ledger.md) | Touch-first supplier ledger workflows, receipt and settlement summaries, import mapping messages, and statement controls |
| [touch-repair-workflow.md](touch-repair-workflow.md) | Touch-first repair and artisan workflow, status confirmations, delivery payment summary, and repair receipt path |
| [touch-finance-workflows.md](touch-finance-workflows.md) | Touch-first expense, transfer, cashbox movement, and close-session confirmations |
| [touch-legacy-import-wizard.md](touch-legacy-import-wizard.md) | Touch wizard for legacy Excel staging, mapping, reconciliation, publication guards, and export |
| [touch-report-export-workflows.md](touch-report-export-workflows.md) | Touch report catalog, financial filters, XLSX/PDF export, print retry messages, and empty report states |
| [touch-settings-permissions.md](touch-settings-permissions.md) | Touch settings and permissions management, sensitive permission confirmations, and masked secret fields |
| [credit-fournisseurs-2026-coverage-plan.md](credit-fournisseurs-2026-coverage-plan.md) | تحليل ملف موردين Excel وخطة تغطيته الكاملة والهجرة والمطابقة |
| [credit-fournisseurs-supplier-implementation-prompts.md](credit-fournisseurs-supplier-implementation-prompts.md) | Prompts متسلسلة لتنفيذ تغطية قسم الموردين من ملف Excel بصورة مدققة |
| [credit-fournisseurs-supplier-baseline.md](credit-fournisseurs-supplier-baseline.md) | Baseline القراءة فقط ومحلل نطاق أوراق الموردين في ملف Excel |
| [supplier-legacy-import-cutover-runbook.md](supplier-legacy-import-cutover-runbook.md) | خطوات backup وmapping والمطابقة والنشر والقطع الآمن عن Excel لدفتر الموردين |
| [architecture.md](architecture.md) | مكونات التطبيق وتدفق التشغيل والملفات الرئيسة |
| [data-model.md](data-model.md) | الجداول الأساسية والعلاقات والحالات المستخدمة |
| [web-api-and-security.md](web-api-and-security.md) | واجهة الويب، API، الحماية، اللغات وDuckDNS |
| [permissions-and-users.md](permissions-and-users.md) | حسابات سطح المكتب وشجرة الصلاحيات والملفات الجاهزة |
| [backup-and-operations.md](backup-and-operations.md) | النسخ الاحتياطي، الأرشيف، السجلات والصيانة |
| [development-and-testing.md](development-and-testing.md) | تنظيم الكود، الاختبارات، البناء وإرشادات التغيير |
| [production-readiness.md](production-readiness.md) | قائمة تحقق ومخاطر يجب إغلاقها قبل نشر فعلي |

## مصادر الحقيقة في الكود

| الموضوع | الملف الرئيس |
| --- | --- |
| بدء التطبيق | `main.py` |
| واجهة الويب وAPI | `app.py` |
| إعدادات ملف JSON | `config.py`, `ui/widgets/settings/settings_tab.py` |
| اتصال MySQL وتهيئة المخطط | `database/base/connection.py`, `database/base/schema_initializer.py` |
| المبيعات | `database/sales_manager/` |
| الدفعات وترقيم الوثائق | `database/client_payment_manager.py`, `database/versement_operations.py` |
| الطباعة وPDF | `ui/tools/invoice_generator.py`, `ui/tools/print_functions.py` |
| الصلاحيات | `permissions_catalog.py`, `permission_profiles.py` |
| النسخ الاحتياطي | `database/base/backup_manager.py`, `database/auto_backup_worker.py` |
| الاختبارات | `test/README.md` |

## مبدأ التوثيق

لا تعتبر عبارة في هذه الوثائق ضمانا قانونيا أو محاسبيا. التطبيق يتعامل مع
عمليات الذهب والمخزون والديون، لكن مالك المتجر مسؤول عن التحقق من المتطلبات
القانونية والضريبية المحلية، وعن النسخ الاحتياطي وأمان الوصول والبيانات.
