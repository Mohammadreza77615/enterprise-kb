# دستیار دانش سازمانی

پروژه‌ای برای پرسش از اسناد سازمان، بازیابی ترکیبی، تولید پاسخ با مدل محلی و جست‌وجوی تیکت پشتیبانی. اسناد نمونه در `data/documents` صرفاً برای آزمایش‌اند و باید با محتوای واقعی و مجاز خودتان جایگزین شوند.

مجموعه فعلی پنج سند انگلیسی تألیفی دارد، نه ۳۰ سند رسمی پیشنهادشده در نقشه‌راه؛ مجوز بازنشر مستندات Qdrant برای این مجموعه تأیید نشده است. به همین دلیل ارزیابی همراه پروژه صرفاً نمونه اولیه است. مدل embedding انتخاب‌شده نیز عمدتاً برای انگلیسی مناسب است و کیفیت پرسش فارسی باید جداگانه سنجیده شود.

## معماری

درخواست به API مبتنی بر FastAPI می‌رسد؛ مسیر پردازش از LangGraph استفاده می‌کند. قطعه‌های اسناد در Qdrant نگهداری و با ترکیب بازیابی برداری و متنی جست‌وجو می‌شوند. مدل sentence-transformers بردار متن را می‌سازد و Ollama پاسخ را به‌صورت محلی تولید می‌کند. اطلاعات تیکت‌ها در SQLite قرار می‌گیرد. مدل‌ها، کیفیت پاسخ و میزان مصرف منابع به دستگاه و داده‌های شما بستگی دارند و نتایج این پروژه روی داده‌های شما هنوز اندازه‌گیری نشده‌اند.

## پیش‌نیازها

- Python 3.11 تا 3.13 و Git برای اجرای محلی؛ Python 3.12 پیشنهاد می‌شود.
- Docker Desktop با Docker Compose برای اجرای سرویس‌ها یا کل برنامه.
- اینترنت برای دریافت بسته‌ها و مدل‌ها در نخستین اجرا، و فضای دیسک و RAM متناسب با مدل انتخابی. تولید پاسخ روی CPU ممکن است کند باشد.

## اجرای با Docker Compose

در PowerShell، از پوشه پروژه:

```powershell
Copy-Item .env.example .env
docker compose up -d --build
docker compose exec ollama ollama pull qwen3:8b
docker compose exec api python -m enterprise_kb.tickets init
docker compose exec api python -m enterprise_kb.retrieval.ingest --directory data/documents --manifest data/manifest.json
```

دریافت مدل ممکن است زمان‌بر باشد. اگر `OLLAMA_MODEL` را در `.env` تغییر دادید، همان مدل را با دستور `ollama pull` دریافت و سرویس API را دوباره ایجاد کنید: `docker compose up -d`. برای دیدن گزارش‌ها `docker compose logs -f api` و برای توقف سرویس‌ها `docker compose down` را اجرا کنید. داده‌های Qdrant، مدل Ollama، کش مدل embedding و پایگاه داده SQLite در volumeهای Docker نگهداری می‌شوند. حذف volumeها داده‌ها را پاک می‌کند.

پس از آماده شدن سرویس، مستندات تعاملی API در `http://localhost:8000/docs` و Qdrant در `http://localhost:6333/dashboard` در دسترس‌اند.

فایل manifest به مسیر مجموعه اسناد، نشانی Qdrant و نام collection وابسته است. برای انتقال به محیط یا مسیر دیگر، از collection و manifest جدا استفاده کنید و اسناد را دوباره وارد کنید؛ manifest را همراه داده‌های خصوصی منتشر نکنید. فایل‌های Markdown به سرآیند YAML شامل `title`، `source`، `version` و `license` نیاز دارند. تغییر و حذف اسناد در اجرای بعدی ingestion همگام می‌شود.

برای ارسال یک پرسش آزمایشی در PowerShell:

```powershell
$body = @{ query = 'How can I request access?' } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/query' -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
```

## اجرای محلی در ویندوز

در این روش Qdrant و Ollama باید روی دستگاه اجرا شوند. می‌توانید فقط این دو سرویس را با Docker اجرا کنید:

```powershell
docker compose up -d qdrant ollama
docker compose exec ollama ollama pull qwen3:8b
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
python -m enterprise_kb.tickets init
python -m enterprise_kb.retrieval.ingest --directory data/documents --manifest data/manifest.json
python -m uvicorn enterprise_kb.api:app --host 127.0.0.1 --port 8000
```

اگر PowerShell فعال‌سازی محیط مجازی را مسدود کرد، به‌جای تغییر سیاست سیستم می‌توانید از `.\.venv\Scripts\python.exe` در دستورات Python استفاده کنید. برای اجرا بدون Docker، Qdrant و Ollama را جداگانه نصب و اجرا کنید و مدل انتخاب‌شده را با `ollama pull qwen3:8b` دریافت کنید. سلامت `/health` تنها نشان می‌دهد API زنده است و آماده بودن سرویس‌ها یا دریافت مدل را بررسی نمی‌کند.

## تنظیمات

نمونه تنظیمات در `.env.example` است. در اجرای محلی آن را به `.env` کپی کنید یا متغیرهای محیطی را مستقیماً تنظیم کنید. Docker Compose نیز فایل `.env` را می‌خواند؛ تنظیمات داخل شبکه کانتینر در `compose.yaml` مشخص شده‌اند.

| متغیر | مقدار پیش‌فرض | کاربرد |
| --- | --- | --- |
| `QDRANT_URL` | `http://localhost:6333` | نشانی Qdrant در اجرای محلی |
| `QDRANT_COLLECTION` | `enterprise_kb` | نام مجموعه اسناد |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | نشانی سرویس مدل |
| `OLLAMA_MODEL` | `qwen3:8b` | مدل تولید متن؛ ابتدا باید دانلود شود |
| `TICKET_DB_PATH` | `data/tickets.db` | مسیر فایل SQLite |
| `REQUEST_TIMEOUT_SECONDS` | `120` | مهلت درخواست به سرویس‌ها، به ثانیه |

## آزمون

در محیط مجازی پس از نصب وابستگی‌های توسعه، `python -m pytest` را اجرا کنید. اجرای آزمون‌ها به‌تنهایی جای ارزیابی کیفیت پاسخ روی اسناد واقعی را نمی‌گیرد.

پس از ورود اسناد به Qdrant، `python -m enterprise_kb.evaluation --output reports/retrieval.json` بازیابی dense، keyword و hybrid را روی پرسش‌های نمونه می‌سنجد. مجموعه کوچک نمونه فقط یک آزمون اولیه است؛ Recall و MRR کیفیت تولید پاسخ یا صحت معنایی ارجاع‌ها را ثابت نمی‌کنند. هیچ نتیجه‌ای تا زمان اجرای واقعی گزارش نشده است. برای بررسی کیفیت پاسخ، پوشش شواهد، ارجاع‌ها و امتناع‌ها را جداگانه به‌صورت دستی بررسی کنید.

## انتشار در GitHub

۱. در GitHub وارد حساب خود شوید و یک repository جدید با نام دلخواه، مثلاً `enterprise-kb`، بسازید. برای جلوگیری از ناسازگاری تاریخچه، مخزن را هنگام ساخت بدون README، فایل `.gitignore` و مجوز اولیه بسازید. در صورت محرمانه بودن پروژه، **Private** را انتخاب کنید.

۲. در PowerShell وارد پوشه پروژه شوید و وضعیت فایل‌ها را بررسی کنید:

```powershell
cd 'PATH_TO_PROJECT'
git init
git status
```

۳. فایل‌هایی را که قرار است منتشر شوند بررسی کنید. هیچ رمز، کلید، سند محرمانه، پایگاه داده واقعی یا فایل `.env` را اضافه نکنید. `.gitignore` جلوی ورود بعضی فایل‌های محلی را می‌گیرد، اما بررسی محتوای اسناد همچنان بر عهده شماست. سپس:

```powershell
git add .
git status
git diff --cached --stat
git commit -m "Initial project"
git branch -M main
```

اگر Git نام و ایمیل خواست، یک‌بار `git config --global user.name "Your Name"` و `git config --global user.email "you@example.com"` را با مشخصات خودتان اجرا کنید و دوباره commit بزنید.

۴. آدرس HTTPS مخزن خالی خود را از دکمه **Code** در GitHub بردارید و به‌جای آدرس نمونه زیر قرار دهید:

```powershell
git remote add origin https://github.com/YOUR_USERNAME/enterprise-kb.git
git push -u origin main
```

در صورت درخواست احراز هویت، با جریان ورود Git Credential Manager یا توکن مناسب GitHub وارد شوید؛ رمز عبور حساب را در دستورها و فایل‌های پروژه قرار ندهید. پس از push صفحه مخزن را تازه‌سازی کنید. گردش کار GitHub Actions در `.github/workflows/ci.yml` آزمون‌ها را اجرا می‌کند؛ نتیجه در زبانه **Actions** قابل مشاهده است.

برای تغییرات بعدی: `git status`، سپس `git add .`، `git commit -m "Describe changes"` و `git push`.

## محدودیت‌ها

این پروژه نقطه شروعی برای توسعه است. پیش از استفاده در محیط عملیاتی، نیازهای احراز هویت و مجوز، جداسازی اسناد کاربران، حفاظت از داده‌ها، پایش، پشتیبان‌گیری و ارزیابی کیفیت را متناسب با محیط خود پیاده‌سازی و بررسی کنید. سرویس‌ها در Compose به localhost متصل شده‌اند؛ آن‌ها را بدون کنترل دسترسی مناسب در شبکه عمومی منتشر نکنید.
