import os

# 测试期间不向后端上报违规记录；上报功能由 test_reporting.py 单独验证
os.environ["LAB_REPORT_VIOLATIONS"] = "0"
