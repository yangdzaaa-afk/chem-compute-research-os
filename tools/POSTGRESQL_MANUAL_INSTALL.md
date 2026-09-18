# PostgreSQL 手动安装指南

## 下载链接

**PostgreSQL 16.6 Windows 二进制文件（便携版）：**

```
https://get.enterprisedb.com/postgresql/postgresql-16.6-1-windows-x64-binaries.zip
```

文件大小：约 200 MB

## 安装步骤

### 1. 下载文件
- 点击上面的链接，或复制到浏览器下载
- 下载位置：建议保存到 `D:\SYSTEM\Desktop\` 或任意临时位置

### 2. 解压文件
- 解压到：`B:\Chem_Compute\tools\postgresql-16\`
- 解压后目录结构应为：
  ```
  B:\Chem_Compute\tools\postgresql-16\
    └── pgsql\
        ├── bin\
        │   ├── postgres.exe
        │   ├── psql.exe
        │   ├── initdb.exe
        │   └── pg_ctl.exe
        ├── lib\
        ├── share\
        └── ...
  ```

### 3. 初始化数据库

打开 PowerShell 或命令提示符，运行：

```powershell
# 创建数据目录
New-Item -ItemType Directory -Path "B:\Chem_Compute\tools\pgdata" -Force

# 初始化数据库集群
B:\Chem_Compute\tools\postgresql-16\pgsql\bin\initdb.exe -D "B:\Chem_Compute\tools\pgdata" -U postgres -E UTF8 --locale=C --auth=trust
```

### 4. 配置 PostgreSQL

编辑 `B:\Chem_Compute\tools\pgdata\postgresql.conf`，添加：

```ini
port = 5432
max_connections = 100
shared_buffers = 128MB
```

编辑 `B:\Chem_Compute\tools\pgdata\pg_hba.conf`，添加：

```
# Chem Compute Test Auth
host    all    all    127.0.0.1/32    trust
host    all    all    ::1/128         trust
```

### 5. 启动 PostgreSQL

```powershell
B:\Chem_Compute\tools\postgresql-16\pgsql\bin\pg_ctl.exe -D "B:\Chem_Compute\tools\pgdata" start
```

### 6. 验证安装

```powershell
# 测试连接
B:\Chem_Compute\tools\postgresql-16\pgsql\bin\psql.exe -U postgres -c "SELECT version();"
```

### 7. 创建测试数据库

```powershell
B:\Chem_Compute\tools\postgresql-16\pgsql\bin\psql.exe -U postgres -c "CREATE DATABASE chem_compute;"
B:\Chem_Compute\tools\postgresql-16\pgsql\bin\psql.exe -U postgres -d chem_compute -f "D:\SYSTEM\Desktop\chem_compute_codex_workspace\deploy\postgres\init.sql"
```

## 管理命令

### 启动 PostgreSQL
```powershell
B:\Chem_Compute\tools\postgresql-16\pgsql\bin\pg_ctl.exe -D "B:\Chem_Compute\tools\pgdata" start
```

### 停止 PostgreSQL
```powershell
B:\Chem_Compute\tools\postgresql-16\pgsql\bin\pg_ctl.exe -D "B:\Chem_Compute\tools\pgdata" stop
```

### 检查状态
```powershell
B:\Chem_Compute\tools\postgresql-16\pgsql\bin\pg_ctl.exe -D "B:\Chem_Compute\tools\pgdata" status
```

### 重启 PostgreSQL
```powershell
B:\Chem_Compute\tools\postgresql-16\pgsql\bin\pg_ctl.exe -D "B:\Chem_Compute\tools\pgdata" restart
```

## 完成后通知我

下载解压完成后，运行上面的初始化和启动命令，然后告诉我：

```
PostgreSQL 已安装并启动
```

我会继续配置测试环境并运行集成测试。

## 连接信息（用于测试）

```
Host: localhost
Port: 5432
User: postgres
Password: (none - trust authentication)
Database: chem_compute
```

## 备用下载源（如果主链接失败）

1. **官方网站**：https://www.enterprisedb.com/download-postgresql-binaries
   - 选择版本：16.6
   - 平台：Windows x86-64
   - 格式：ZIP Archive

2. **PostgreSQL 官方**：https://www.postgresql.org/download/windows/
   - 选择 "Download the installer" 或 "Binary packages"
