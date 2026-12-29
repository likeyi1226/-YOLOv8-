# 数据库

- `init.sql`：建库（`lab_safety`）+ 11 张业务表，MySQL 8.0+。
- 首次初始化（项目根目录）：

```powershell
mysql --default-character-set=utf8mb4 -u root -p -e "source database/init.sql"
```

- 创建应用账号（在 MySQL 客户端中执行，密码可自行修改，并同步改 `backend/.env`）：

```sql
CREATE USER IF NOT EXISTS 'lab_user'@'localhost' IDENTIFIED BY 'lab_pass';
CREATE USER IF NOT EXISTS 'lab_user'@'127.0.0.1' IDENTIFIED BY 'lab_pass';
GRANT ALL PRIVILEGES ON lab_safety.* TO 'lab_user'@'localhost';
GRANT ALL PRIVILEGES ON lab_safety.* TO 'lab_user'@'127.0.0.1';
FLUSH PRIVILEGES;
```

- 演示种子数据由后端脚本生成（可重复执行）：

```powershell
cd backend
python -m app.scripts.seed
```

> 如果之前装过旧版表结构，需要重置时才手动删库；`init.sql` 使用 `CREATE TABLE IF NOT EXISTS`，不会覆盖已有表。
