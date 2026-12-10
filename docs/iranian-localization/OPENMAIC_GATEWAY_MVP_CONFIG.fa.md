# راه‌اندازی فنی Gateway کلاس هوشمند (نسخه MVP)

> این سند راهنمای پیکربندی است؛ سرویس به‌صورت پیش‌فرض خاموش است و هیچ کلید یا نشانی واقعی در مخزن قرار نمی‌گیرد.

## وضعیت قابلیت

- فقط فراگیران دارای حساب کاربری مرتبط با پرونده Student و ثبت‌نام تأییدشده با وضعیت Running مجازند.
- نقش مربی و مدیر در این MVP عمداً پشتیبانی نمی‌شود و باید در فاز بعدی با مدل انتساب مدرس پیاده‌سازی شود.
- Grant یک‌بارمصرف با ۳۲ بایت تصادفی ساخته می‌شود؛ فقط SHA-256 آن در DocType خصوصی `OpenMAIC Launch Grant` ذخیره می‌شود.
- اعتبار Grant حداکثر ۶۰ ثانیه است. مصرف با قفل ردیف دیتابیس انجام می‌شود تا دو تبادل هم‌زمان نتوانند یک Grant را دوبار مصرف کنند.
- Assertion با RS256 و اعتبار ۵ دقیقه صادر می‌شود. شناسه کاربر و دوره با HMAC مستعار می‌شوند؛ ایمیل، کد ملی و شماره تماس در claimها قرار نمی‌گیرند.
- endpoint کلید عمومی فقط JWK عمومی را منتشر می‌کند؛ کلید خصوصی هرگز در پاسخ API برگردانده نمی‌شود.
- هیچ endpointی نمره رسمی، حضور و غیاب یا گواهینامه را تغییر نمی‌دهد.

## تنظیمات محرمانه سمت Frappe

مقادیر زیر باید در `site_config.json` محیط آزمایشی یا در secret manager نصب شوند؛ هرگز در Git، frontend، فایل پیکربندی قابل‌انتشار یا log قرار نگیرند:

```json
{
  "openmaic_enabled": false,
  "openmaic_launch_url": "https://YOUR-OPENMAIC-HOST/auth/education-yarh",
  "openmaic_service_user": "openmaic-service@YOUR-DOMAIN",
  "openmaic_jwt_issuer": "https://YOUR-EDUCATION-HOST",
  "openmaic_jwt_audience": "openmaic",
  "openmaic_jwt_kid": "openmaic-rsa-2026-01",
  "openmaic_jwt_private_key": "-----BEGIN PRIVATE KEY-----\\nREPLACE_WITH_PRIVATE_KEY\\n-----END PRIVATE KEY-----",
  "openmaic_subject_hmac_key": "REPLACE_WITH_RANDOM_SECRET_OF_AT_LEAST_32_BYTES"
}
```

- ابتدا `openmaic_enabled` را `false` نگه دارید.
- کلید RSA حداقل ۳۰۷۲ بیت و کلید HMAC تصادفی مستقل با حداقل ۳۲ بایت entropy تولید شود.
- حساب `openmaic_service_user` باید حساب فنی مجزا و دارای API key/secret مختص خودش باشد. دسترسی آن فقط برای تبادل Grant است؛ کلید API در سمت سرور OpenMAIC نگهداری و دوره‌ای چرخانده شود.
- کلید خصوصی RSA، کلید HMAC و API secret هرگز به مرورگر یا مخزن منتقل نشوند.
- پس از نصب DocType و آماده‌شدن OpenMAIC owner-auth، ابتدا در محیط آزمایشی با داده مصنوعی پیکربندی شود.

## APIهای پیاده‌سازی‌شده

### ایجاد Grant با نشست آموزش‌یار

`POST /api/method/education.api.openmaic.create_launch_grant`

بدنه نمونه:

```json
{"course":"COURSE-001","return_path":"/classroom"}
```

کاربر باید نشست معتبر Frappe داشته باشد. شناسه فراگیر از `frappe.session.user` و پرونده Student استخراج می‌شود؛ ورودی مرورگر قادر به تعیین user، student یا role نیست.

### تبادل Grant با حساب سرویس

`POST /api/method/education.api.openmaic.exchange_launch_grant`

بدنه نمونه:

```json
{"grant_code":"ONE_TIME_CODE"}
```

احراز هویت با API token استاندارد Frappe انجام می‌شود و نام کاربر نشست باید دقیقاً با `openmaic_service_user` برابر باشد.

### کلیدهای عمومی

`GET /api/method/education.api.openmaic.jwks`

فقط JWK عمومی فعال را برمی‌گرداند.

## موارد مسدودکننده پیش از پایلوت

1. پیاده‌سازی و آزمون owner-auth در OpenMAIC با اعتبارسنجی issuer، audience، امضا، exp، nbf و kid.
2. تنظیم `anonymousFallback: false` در OpenMAIC و آزمون رد کاربر ناشناس.
3. محدودسازی شبکه و rate limit در reverse proxy/WAF برای endpointهای Gateway.
4. آزمون end-to-end مصرف هم‌زمان Grant، replay، انقضا، لغو ثبت‌نام و جداسازی tenant.
5. تعیین سیاست retention و پاک‌سازی امن رکوردهای Grant منقضی.
6. بررسی کلیدها و تنظیمات محیطی توسط مدیر سامانه پیش از فعال‌سازی.

تا زمان تکمیل این موارد، پرچم قابلیت خاموش باقی می‌ماند و این MVP برای داده عملیاتی یا کلاس واقعی تأیید نشده است.
