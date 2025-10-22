Myapp - 小学四则运算题目生成与批改

运行环境：Python 3.8+

用法示例（PowerShell 下）:

生成 10 道题，数值范围小于 10：

```powershell
python .\Myapp.py -n 10 -r 10
```

批改题目：

```powershell
python .\Myapp.py -e .\Exercises.txt -a .\Answers.txt
```

输出文件：

- `Exercises.txt`：题目，每行一个，格式如 `1/2 + 3 =`
- `Answers.txt`：对应答案，每行一个，分数按 `3/5` 或混合数 `2'3/8` 格式
- `Grade.txt`：批改结果，包含 Correct 和 Wrong 列表

注意：生成模式必须同时给出 `-n` 和 `-r` 参数；`-r` 为上界（不包含），必须为正整数。程序支持最多生成 10000 道题。
