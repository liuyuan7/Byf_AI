# BYF·聚途平台（JuTu）

半挂车外贸业务平台：质检资料、询价报价、供应商管理、后台管理。
后端 Django 5 + DRF（本地 SQLite，部署切 PostgreSQL）；前端 Vue 3 + Element Plus（`frontend/`，已可用）。

> 需求文档：`../output/聚途平台需求规划文档.md`（V0.10）
> 技术方案：`../output/技术文档/聚途平台技术方案与数据库设计.md`（V1.10）
> 使用手册：`../output/聚途使用手册/聚途平台用户使用手册.html`

---

## 一、本地跑起来（Windows）

**双击 `backend\run_dev.bat` 就行**，也可以在命令行里：

```bat
cd backend
run_dev.bat            REM 启动（默认 8000 端口）
run_dev.bat --check    REM 只做环境自检，不启动服务
run_dev.bat --port 8011
```

脚本每次启动都会按顺序做 6 步，**任何一步不过就停下并告诉你原因**，不会带着残缺环境去跑服务：

| 步骤 | 检查什么 | 不通过时怎么处理 |
|---|---|---|
| 1 解释器 | PATH 里有没有 Python，版本是否 ≥ 3.10 | 提示去装 Python，并说明要勾选 `Add python.exe to PATH` |
| 2 虚拟环境 | `.venv\Scripts\python.exe` 是否存在、能否执行 | 自动创建；已损坏则删除重建 |
| 3 配置文件 | `.env` 是否存在 | 从 `.env.example` 复制一份（默认 SQLite，无需改） |
| 4 **依赖包** | 逐个 `import` 校验 `requirements.txt` 里的关键包、比对版本、比对 `requirements.txt` 的 MD5 快照 | 缺包或清单有变动 → 自动 `pip install`；默认源失败自动换清华镜像；装完再自检一次，仍不通过就报错停住 |
| 5 数据库 | `migrate` 是否成功 | 提示检查 `.env` 或删除 `db.sqlite3` 重来 |
| 6 启动 | `runserver`，屏幕打印地址与初始账号 | — |

关于第 4 步的几个实现细节，都是踩过坑才这么写的：

- **不只看 `pip list`，而是真的 `import`**：包装上但 import 报错（比如 DLL 缺失、装在别的解释器里）`pip list` 是看不出来的；
- **用 MD5 快照判断"要不要重装"**：快照存在 `.venv\jutu-deps.stamp`，放进虚拟环境内部，删掉 `.venv` 时一起消失，不会出现"环境没了但快照还在"的错判；以后往 `requirements.txt` 加包，直接重跑脚本即可自动安装，不用手动 `pip install`；
- **依赖检查必须在 `.venv` 解释器里跑**：`bootstrap.py` 建完虚拟环境会重新用 `.venv` 的 python 启动自己，否则查的是系统 Python 的 site-packages，会一直误判缺包；
- **`run_dev.bat` 只写 ASCII**：cmd 是按字节偏移读批处理文件的，文件里有中文（UTF-8 多字节）后行会被读偏，实测会冒出 `'v.bat' 不是内部或外部命令` 这种怪错。所以 bat 只负责找 python，逻辑和中文提示都在 `bootstrap.py` / `check_deps.py` 里。

想跳过启动、单独体检：

```bat
cd backend
.venv\Scripts\python.exe check_deps.py          REM 只查依赖
.venv\Scripts\python.exe bootstrap.py --check   REM 全流程自检
```

打开 <http://127.0.0.1:8000/api/health>，返回 `{"code":0,...}` 即正常。

### 不想用脚本的手动方式

```bat
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

copy .env.example .env
REM 首次：建表 + 初始化权限/角色/账号
python manage.py migrate
python manage.py seed_init

python manage.py runserver 0.0.0.0:8000
```

### 起前端（体验完整界面）

双击 `frontend\start_frontend.bat`，或：

```bat
cd frontend
start_frontend.bat        REM 首次自动 npm install，然后起 dev server
```

打开 <http://localhost:5173>（前端会自动把 /api 代理到 8000 后端）。前后端都要在运行。

### 体验路线（5 分钟能走完主流程）

| 角色 | 账号 | 能体验什么 |
|---|---|---|
| 供应商 | 13900000001 / Supplier@123 | 上传质检资料：选产品配置 → 填批次 → 按模板填检测项 → 提交 |
| 质检员 | 13900000002 / Passw0rd123 | 公共池领取 → 逐行给结论（支持部分退回）→ 供应商收到站内信 |
| 销售 | 13900000003 / Passw0rd123 | 新建询价（单号可中文）→ 提交 → 看报价结果 |
| 采购 | 13900000004 / Passw0rd123 | 领取询价 → 提交成本（两版本）→ 进入待报价 |
| 报价员 | 13900000005 / Passw0rd123 | 看成本 → 出报价 → 销售收到通知 |
| 老板 | 13900000006 / Passw0rd123 | 询价总览：能看到成本与报价 |
| 管理员 | 13800000000 / Admin@123 | 用户/角色/供应商/产品/字段/通知/审计全后台 |

右上角铃铛 = 消息中心（所有角色）：每条业务动作都有一份站内信。

## 二、启动后怎么验证

三种方式，按省事程度排序：

**① 浏览器看健康检查（10 秒）**

打开 <http://127.0.0.1:8000/api/health>，返回 `{"code":0,"data":{"db":true,...}}` 即服务正常、数据库连通。

**② 跑冒烟脚本（推荐，不需要装任何接口工具）**

```bat
cd backend
.venv\Scripts\python.exe smoke_test.py          REM 只读检查，19 项左右
.venv\Scripts\python.exe smoke_test.py --full   REM 加写操作：建临时用户、传/删附件
.venv\Scripts\python.exe smoke_test.py --base http://127.0.0.1:8011   --port 换了端口时
```

逐项打印 `[OK]/[FAIL]`，最后汇总并给出退出码（0 全过 / 1 有失败），可以直接接 CI。覆盖场景：

- 只读：健康检查、管理员登录（权限码 + 菜单）、/api/me、用户/角色/供应商/审计列表、权限树、错误密码被拒（401 + 统一文案）、未带 token 被拒；
- `--full` 追加：创建临时用户（19900000099）→ 用初始密码登录（校验强制改密）→ 停用后登录被拒 → 上传附件 → 下载比对内容 → 删除附件。重复运行安全，会自动重置这个测试账号的密码；测试账号保留作为留痕，不会动其他数据。

**③ 接口工具（Apifox / Postman / curl）**

想单个接口细调时用。三个要点：

1. 先调 `POST /api/auth/login` 拿 `access_token`；
2. 后续请求加请求头 `Authorization: Bearer <access_token>`（Apifox/Postman 可在目录级设置，不用每个接口手动加）；
3. 响应统一为 `{"code":0,"message":"ok","data":{}}`，看 `code` 而不是 HTTP 状态码（401/403/429 两者一致，参数错误是 HTTP 200 + code 400）。

接口清单见下方「已实现接口」。也可以直接用 Django 自带测试套件做回归：

```bat
python manage.py test apps.core
```

## 三、初始账号

| 角色 | 手机号 | 密码 |
|---|---|---|
| 管理员 | 13800000000 | Admin@123 |
| 质检员 王芳 | 13900000002 | Passw0rd123 |
| 销售 陈静 | 13900000003 | Passw0rd123 |
| 采购 李强 | 13900000004 | Passw0rd123 |
| 报价 张敏 | 13900000005 | Passw0rd123 |
| 老板 刘总 | 13900000006 | Passw0rd123 |
| 供应商 赵经理 | 13900000001 | Supplier@123 |

除管理员外，其余账号首次登录会强制改密（`must_change_pwd=true`）。

## 四、接口约定

统一响应体，前端只判断 `code`：

```json
{"code": 0, "message": "ok", "data": {}}
```

- `code=0` 成功；`400` 参数/业务校验失败；`401` 未登录或登录失效；`403` 无权限；`404` 不存在；`429` 访问过于频繁；`500` 服务端错误。
- HTTP 状态码与 `code` 保持一致（401/403/429 会真的返回对应状态码），便于前端拦截器跳登录页。
- 鉴权：`Authorization: Bearer <access_token>`。

### 已实现接口

| 模块 | 方法 | 路径 | 说明 |
|---|---|---|---|
| 认证 | POST | `/api/auth/login` | 普通用户登录（手机号 + 密码） |
| 认证 | POST | `/api/auth/admin-login` | 管理入口登录（多校验 `admin:entry`） |
| 认证 | POST | `/api/auth/refresh` | 刷新 access token |
| 认证 | POST | `/api/auth/logout` | 退出（token_version+1，旧 token 立即失效） |
| 认证 | GET | `/api/me` | 当前用户 + 权限码 |
| 认证 | POST | `/api/me/password` | 修改密码 |
| 用户 | GET | `/api/admin/users` | 列表（keyword/status/role/user_type/supplier_id） |
| 用户 | POST | `/api/admin/users/create` | 新建（返回初始密码） |
| 用户 | GET/PUT | `/api/admin/users/{id}` | 详情 / 编辑（可改角色） |
| 用户 | POST | `/api/admin/users/{id}/status` | 启用 / 冻结 / 停用（立即踢下线） |
| 用户 | POST | `/api/admin/users/{id}/reset-password` | 重置密码 |
| 用户 | GET | `/api/admin/users/template` | 下载导入模板 |
| 用户 | POST | `/api/admin/users/import` | Excel 导入（重复行跳过，逐行返回原因） |
| 角色 | GET | `/api/admin/roles` | 角色列表 |
| 角色 | POST | `/api/admin/roles/create` | 新建角色 |
| 角色 | PUT | `/api/admin/roles/{id}` | 编辑角色 |
| 角色 | POST | `/api/admin/roles/{id}/delete` | 删除角色（内置拒删；无角色用户转待分配） |
| 角色 | GET | `/api/admin/permissions/tree` | 权限树（可带 `role_id` 显示勾选） |
| 角色 | PUT | `/api/admin/roles/{id}/permissions` | 保存角色权限（立即失效缓存） |
| 供应商 | GET | `/api/suppliers` | 列表 |
| 供应商 | POST | `/api/suppliers/create` | 新建 |
| 供应商 | GET/PUT | `/api/suppliers/{id}` | 详情（含账号列表）/ 编辑 |
| 审计 | GET | `/api/admin/audit-logs` | 审计日志（module/action/account/result/日期） |
| 文件 | POST | `/api/files` | 上传（multipart：file + biz_type + biz_id） |
| 文件 | GET | `/api/files/{id}` | 下载（后端校验后回流） |
| 文件 | POST | `/api/files/{id}/delete` | 删除（仅本人或管理员） |
| 文件 | GET | `/api/files/by-biz` | 按业务对象列附件 |

## 五、测试

```bat
cd backend
python manage.py test            # 全部
python manage.py test apps.core  # 只跑核心
```

现有 29 个用例，覆盖：登录失败统一文案、锁定不累加、管理入口权限、退出使旧 token 失效、改密踢线、
无权限 403、改权限立即生效、内置角色拒删、删角色后用户转待分配、Excel 导入重复行跳过；业务流全链路（质检部分退回/整改补行/通过行保护、询价三端流转、成本对销售不可见、供应商隔离、消息中心已读）。

## 六、目录结构

```
jutu/
├─ backend/
│  ├─ config/            # settings / urls
│  ├─ apps/
│  │  ├─ core/           # 用户、角色、权限、供应商、审计、附件、系统参数
│  │  ├─ product/        # 产品族 + 产品配置（版本）
│  │  ├─ qc/             # 质检：合同 → 产品行 → 批次
│  │  ├─ inquiry/        # 询价：成本版本 + 报价版本
│  │  └─ notify/         # 通知：站内信强制副本 + 钉钉队列 + 月度配额
│  ├─ run_dev.bat        # 一键启动（纯 ASCII 引导，逻辑在 bootstrap.py）
│  ├─ bootstrap.py       # 启动自检：Python → venv → .env → 依赖 → 建表 → 初始数据 → 起服务
│  ├─ check_deps.py      # 依赖自检（import 校验 + requirements.txt MD5 快照）
│  ├─ smoke_test.py      # 启动后的冒烟测试（不依赖接口工具，--full 含写操作）
│  ├─ .env.example
│  └─ requirements.txt
├─ frontend/
│  ├─ start_frontend.bat # 前端一键启动（首次自动 npm install）
│  ├─ src/
│  │  ├─ api/http.js     # axios 封装：token 刷新、统一错误提示
│  │  ├─ store/user.js   # 登录态（token/权限码，localStorage 持久化）
│  │  ├─ router/         # 路由 + 按权限码守卫
│  │  ├─ layout/         # 侧边菜单（按角色权限生成）+ 消息铃铛
│  │  ├─ components/     # 动态字段渲染、附件上传下载
│  │  └─ views/          # login/messages + qc 4 页 + inq 4 页 + admin 7 页
│  └─ dist/              # npm run build 产物（部署用）
└─ deploy/               # Docker Compose / Nginx（后续）
```

## 七、部署前必做

1. `.env` 里换掉 `DJANGO_SECRET_KEY` 与 `JWT_SECRET`，`DJANGO_DEBUG=0`；
2. `DB_ENGINE=postgres`，填库名账号密码；
3. `REDIS_URL` 指向 Redis（否则登录限流与通知节拍只在单进程内有效）；
4. 钉钉凭证只放 `.env`，并到钉钉后台**轮换一次 Secret**；
5. `STORAGE_BACKEND=minio` 并配好桶，附件不要落在容器本地磁盘；
6. 首次部署执行一次 `python manage.py migrate && python manage.py seed_init`。
