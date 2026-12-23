"""
BYF·聚途平台 —— Django 配置
单文件配置，全部通过环境变量切换（.env），本地与容器同一套代码。
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env(key: str, default: str = "") -> str:
    return os.getenv(key, default)


def env_bool(key: str, default: bool = False) -> bool:
    return env(key, "1" if default else "0").lower() in ("1", "true", "yes", "on")


def env_int(key: str, default: int) -> int:
    try:
        return int(env(key, str(default)))
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------- 基础
SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-me-in-production")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h.strip() for h in env("DJANGO_ALLOWED_HOSTS", "*").split(",") if h.strip()]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "apps.core",
    "apps.product",
    "apps.qc",
    "apps.inquiry",
    "apps.material",
    "apps.notify",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "apps.core.middleware.RequestContextMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": []},
    }
]

# ---------------------------------------------------------------- 数据库
# 本地默认 SQLite（零配置可直接跑）；部署时 DB_ENGINE=postgres 切 PostgreSQL
if env("DB_ENGINE", "sqlite") == "postgres":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("DB_NAME", "jutu"),
            "USER": env("DB_USER", "jutu"),
            "PASSWORD": env("DB_PASSWORD", "jutu"),
            "HOST": env("DB_HOST", "127.0.0.1"),
            "PORT": env("DB_PORT", "5432"),
            "CONN_MAX_AGE": 60,
            "OPTIONS": {"connect_timeout": 5},
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            "OPTIONS": {"timeout": 20},
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "core.SysUser"

# ---------------------------------------------------------------- 国际化
LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------- 静态与媒体
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# ---------------------------------------------------------------- DRF
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.core.auth.JWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["apps.core.permissions.IsAuthenticatedStrict"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_PAGINATION_CLASS": None,
}

# ---------------------------------------------------------------- CORS
CORS_ALLOW_ALL_ORIGINS = env_bool("CORS_ALLOW_ALL", DEBUG)
CORS_ALLOWED_ORIGINS = [o.strip() for o in env("CORS_ALLOWED_ORIGINS", "").split(",") if o.strip()]
CORS_ALLOW_HEADERS = [
    "accept", "accept-encoding", "authorization", "content-type", "origin",
    "user-agent", "x-requested-with", "x-request-id",
]

# ---------------------------------------------------------------- 业务配置（可由后台 sys_config 覆盖）
JWT_SECRET = env("JWT_SECRET", SECRET_KEY)
JWT_ACCESS_MINUTES = env_int("JWT_ACCESS_MINUTES", 120)
JWT_REFRESH_DAYS = env_int("JWT_REFRESH_DAYS", 7)

LOGIN_FAIL_LIMIT = env_int("LOGIN_FAIL_LIMIT", 5)
LOGIN_LOCK_MINUTES = env_int("LOGIN_LOCK_MINUTES", 30)
LOGIN_IP_LIMIT_PER_MIN = env_int("LOGIN_IP_LIMIT_PER_MIN", 10)

PWD_MIN_LENGTH = env_int("PWD_MIN_LENGTH", 8)

ATTACH_MAX_MB = env_int("ATTACH_MAX_MB", 50)
ATTACH_ALLOWED_EXT = ["pdf", "jpg", "jpeg", "png", "xlsx", "xls", "doc", "docx", "zip", "rar"]

# 文件存储：local（本地磁盘，默认）| minio（对象存储）
STORAGE_BACKEND = env("STORAGE_BACKEND", "local")
MINIO_ENDPOINT = env("MINIO_ENDPOINT", "127.0.0.1:9000")
MINIO_ACCESS_KEY = env("MINIO_ACCESS_KEY", "")
MINIO_SECRET_KEY = env("MINIO_SECRET_KEY", "")
MINIO_BUCKET = env("MINIO_BUCKET", "jutu")
MINIO_SECURE = env_bool("MINIO_SECURE", False)

# 通知：全局发送速度与月度配额
NOTIFY_RATE_PER_SECOND = env_int("NOTIFY_RATE_PER_SECOND", 1)
NOTIFY_MONTHLY_LIMIT = env_int("NOTIFY_MONTHLY_LIMIT", 10000)
NOTIFY_MANUAL_MAX_BATCH = env_int("NOTIFY_MANUAL_MAX_BATCH", 200)
NOTIFY_MAX_RETRY = env_int("NOTIFY_MAX_RETRY", 3)
NOTIFY_QUIET_HOURS = env("NOTIFY_QUIET_HOURS", "22:00-08:00")

# 钉钉（正式环境请只放在 .env，不要写进代码）
DINGTALK_CLIENT_ID = env("DINGTALK_CLIENT_ID", "")
DINGTALK_CLIENT_SECRET = env("DINGTALK_CLIENT_SECRET", "")
DINGTALK_AGENT_ID = env("DINGTALK_AGENT_ID", "")

# ---------------------------------------------------------------- 材料行情自动同步（预留付费接口）
# 当前默认 manual：公开数据手工登记 / 导入，不自动拉取。
# 后续开通 Mysteel 等付费接口后，只需在 .env 填凭证并在后台切换 provider，无需改代码。
MAT_PRICE_PROVIDER = env("MAT_PRICE_PROVIDER", "manual")
MAT_PRICE_SYNC_ENABLED = env_bool("MAT_PRICE_SYNC_ENABLED", False)
MAT_EXCEL_DIR = env("MAT_EXCEL_DIR", "")

# Mysteel MDS 数据对接服务（签约后由客户经理交付）
MYSTEEL_MDS_API_URL = env("MYSTEEL_MDS_API_URL", "")
MYSTEEL_MDS_APP_KEY = env("MYSTEEL_MDS_APP_KEY", "")
MYSTEEL_MDS_SECRET = env("MYSTEEL_MDS_SECRET", "")

# Mysteel AI 生产力平台 / Skills 开放平台 Key
MYSTEEL_AI_API_KEY = env("MYSTEEL_AI_API_KEY", "")
MYSTEEL_AI_API_URL = env("MYSTEEL_AI_API_URL", "")

# 国家统计局免费基准 API（可选，仅覆盖少数大宗基准与 20# 无缝管）
NBS_API_URL = env("NBS_API_URL", "https://data.stats.gov.cn/easyquery.htm")

# 任务领取默认时限（分钟）
TASK_TIMEOUT_QC_MINUTES = env_int("TASK_TIMEOUT_QC_MINUTES", 240)
TASK_TIMEOUT_INQUIRY_MINUTES = env_int("TASK_TIMEOUT_INQUIRY_MINUTES", 480)

# ---------------------------------------------------------------- 缓存
# 本地默认进程内缓存；部署时 REDIS_URL=redis://redis:6379/1 切 Redis
if env("REDIS_URL", ""):
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": env("REDIS_URL"),
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "jutu-local",
        }
    }

# ---------------------------------------------------------------- 日志
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "std": {"format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "std"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "jutu": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO"), "propagate": False},
    },
}
