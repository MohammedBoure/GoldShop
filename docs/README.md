# GoldShop Documentation

تم تنظيم التوثيق إلى ثلاثة مسارات حتى يكون من السهل معرفة ما هو توثيق رسمي ثابت وما هو مسار عمل مؤقت أو خطة تنفيذ.

## Structure

| Folder | Purpose |
| --- | --- |
| [official/](official/README.md) | التوثيق الفعلي للبرنامج: التشغيل، المستخدم، قاعدة البيانات، الصلاحيات، الاختبارات، وجاهزية الإنتاج. |
| [domains/](domains/README.md) | توثيق متخصص حسب مجال داخل البرنامج مثل `versements` وتجربة شاشة اللمس. |
| [workflows/](workflows/README.md) | وثائق سير العمل المؤقتة، خطط التنفيذ، prompts، وملفات gap analysis. الملفات هنا مرقمة حسب ترتيب العمل. |
| [dev/](dev/) | ملفات مساعدة للتطوير مثل رسائل commit محفوظة مؤقتا. |

## Quick Access

| Need | Start Here |
| --- | --- |
| استخدام البرنامج يوميا | [official/01-user-guide.md](official/01-user-guide.md) |
| المبيعات، الفواتير، والدفعات | [official/02-sales-and-versements.md](official/02-sales-and-versements.md) |
| تثبيت وتشغيل النظام | [official/03-installation-and-configuration.md](official/03-installation-and-configuration.md) |
| النسخ الاحتياطي والتشغيل | [official/04-backup-and-operations.md](official/04-backup-and-operations.md) |
| الصلاحيات والمستخدمون | [official/06-permissions-and-users.md](official/06-permissions-and-users.md) |
| نموذج قاعدة البيانات | [official/08-data-model.md](official/08-data-model.md) |
| التطوير والاختبارات | [official/09-development-and-testing.md](official/09-development-and-testing.md) |
| جاهزية الإنتاج | [official/10-production-readiness.md](official/10-production-readiness.md) |
| سياسة ترقيم versements | [domains/versements/01-numbering-policy.md](domains/versements/01-numbering-policy.md) |
| تجربة شاشة اللمس | [domains/touch/README.md](domains/touch/README.md) |
| تغطية ملفات Excel والنواقص | [workflows/02-excel-full-coverage-gaps.md](workflows/02-excel-full-coverage-gaps.md) |

## Rules

- ضع وثائق البرنامج المعتمدة في `official/`.
- ضع خطط التنفيذ المؤقتة وprompts وrunbooks داخل `workflows/` مع رقم ترتيبي في بداية الاسم.
- ضع الوثائق المتخصصة التي تخص مجالا واحدا داخل `domains/<domain>/`.
- عند انتقال وثيقة مؤقتة إلى سياسة معتمدة، انقلها من `workflows/` إلى `official/` أو `domains/` حسب مكانها الطبيعي.
