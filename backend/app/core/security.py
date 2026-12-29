"""密码哈希工具（M1 会在此基础上增加 JWT 与登录鉴权）。"""
import bcrypt


def hash_password(password: str) -> str:
    """对明文密码做 bcrypt 哈希，返回可入库的 UTF-8 字符串。"""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """校验明文密码与哈希是否匹配。"""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), password_hash.encode("utf-8")
        )
    except (ValueError, TypeError):
        return False
