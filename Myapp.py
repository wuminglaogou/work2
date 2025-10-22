#!/usr/bin/env python3
"""
Myapp.py - 小学四则运算题目生成与批改

用法示例:
  生成 10 道题（数值 < 10）：
    Myapp.py -n 10 -r 10
  批改题目：
    Myapp.py -e Exercises.txt -a Answers.txt

支持：
 - 自然数与真分数（用 Fraction 内部表示）
 - 四则运算、括号，运算符数量 ≤ 3
 - 生成题目不重复（考虑 + 和 × 的交换对称）
 - 题目中不会产生负数，中间除法结果为真分数
 - 输出 Exercises.txt, Answers.txt, Grade.txt
"""
from __future__ import annotations
import sys
import argparse
import random
from fractions import Fraction
from typing import Union, Tuple, List, Optional, Set
import os

Number = Union[int, Fraction]

# Utilities for formatting numbers according to spec

def format_number(n: Number) -> str:
    if isinstance(n, int):
        return str(n)
    # Fraction: need to present proper fraction or mixed number (like 2'3/8)
    if n.numerator >= n.denominator:
        whole = n.numerator // n.denominator
        rem = n.numerator % n.denominator
        if rem == 0:
            return str(whole)
        return f"{whole}'{rem}/{n.denominator}"
    else:
        return f"{n.numerator}/{n.denominator}"


def parse_number_token(token: str) -> Number:
    # parse formats like 2'3/8 or 3/5 or integer
    if "'" in token:
        whole, frac = token.split("'", 1)
        a, b = frac.split('/')
        return Fraction(int(whole) * int(b) + int(a), int(b))
    if '/' in token:
        a, b = token.split('/')
        return Fraction(int(a), int(b))
    return int(token)

# Expression AST
class Expr:
    def eval(self) -> Fraction:
        raise NotImplementedError
    def to_string(self) -> str:
        raise NotImplementedError
    def key(self) -> str:
        # canonical key used to deduplicate under allowed commutativity of + and *
        raise NotImplementedError

class Num(Expr):
    def __init__(self, v: Number):
        if isinstance(v, int):
            self.v = v
        else:
            # ensure Fraction
            self.v = Fraction(v)
    def eval(self) -> Fraction:
        return Fraction(self.v)
    def to_string(self) -> str:
        return format_number(self.v)
    def key(self) -> str:
        return self.to_string()

class Op(Expr):
    def __init__(self, left: Expr, op: str, right: Expr):
        self.left = left
        self.op = op
        self.right = right
    def eval(self) -> Fraction:
        a = self.left.eval()
        b = self.right.eval()
        if self.op == '+':
            return a + b
        if self.op == '-':
            return a - b
        if self.op == '*':
            return a * b
        if self.op == '/':
            return a / b
        raise ValueError('Unknown op')
    def to_string(self) -> str:
        # add parentheses when child is an Op
        left = self.left.to_string()
        right = self.right.to_string()
        if isinstance(self.left, Op):
            left = f"({left})"
        if isinstance(self.right, Op):
            right = f"({right})"
        return f"{left} {self.op} {right}"
    def key(self) -> str:
        # For + and *, canonicalize by sorting operand keys when possible, but only for direct children
        if self.op in ('+', '*'):
            # For commutativity, but must respect structure: only swap children at this node
            lkey = self.left.key()
            rkey = self.right.key()
            if lkey <= rkey:
                return f"({lkey}{self.op}{rkey})"
            else:
                return f"({rkey}{self.op}{lkey})"
        else:
            return f"({self.left.key()}{self.op}{self.right.key()})"

# Generate numbers: natural numbers and proper fractions (真分数)

def gen_number(maxv: int) -> Number:
    # choose natural number or proper fraction
    # We'll include 0 as natural
    if maxv <= 1:
        return 0
    if random.random() < 0.5:
        return random.randint(0, maxv-1)
    # proper fraction: numerator < denominator, denominator in [2, maxv]
    den = random.randint(2, max(2, maxv-1))
    num = random.randint(1, den-1)
    return Fraction(num, den)

# Helpers for constructing expressions with constraints

def count_ops(e: Expr) -> int:
    if isinstance(e, Num):
        return 0
    assert isinstance(e, Op)
    return 1 + count_ops(e.left) + count_ops(e.right)

# ensure no negative intermediate results and divisions yield proper fraction

def valid_expr(e: Expr) -> bool:
    try:
        _ = e.eval()
    except Exception:
        return False
    # check no negative in any subexpression
    def check_nonneg(node: Expr) -> bool:
        if isinstance(node, Num):
            return True
        a = node.eval()
        if a < 0:
            return False
        if node.op == '/':
            # result must be proper fraction (i.e., numerator < denominator)
            val = node.eval()
            # val must be Fraction and <1 and >0
            if not isinstance(val, Fraction):
                return False
            if val >= 1 or val <= 0:
                return False
            # Additionally, ensure divisor != 0
        return check_nonneg(node.left) and check_nonneg(node.right)
    return check_nonneg(e)

# Build random expression with up to max_ops operators

def gen_expr(max_ops: int, maxv: int) -> Expr:
    # random shape generation: either number or op(join two subexpr)
    if max_ops == 0:
        return Num(gen_number(maxv))
    # choose number of ops for left and right
    left_ops = random.randint(0, max_ops-1)
    right_ops = max_ops-1-left_ops
    left = gen_expr(left_ops, maxv)
    right = gen_expr(right_ops, maxv)
    op = random.choice(['+', '-', '*', '/'])
    # For subtraction, ensure left >= right by adjusting numbers if needed
    if op == '-':
        # try to adjust by swapping to make left >= right
        # If left.eval() < right.eval(), swap left and right
        try:
            if left.eval() < right.eval():
                left, right = right, left
        except Exception:
            pass
    if op == '/':
        # ensure right.eval() != 0 and left/right is proper fraction
        # We'll try to ensure left < right so result is proper fraction
        # If left >= right, swap
        try:
            # if right is numeric zero, regenerate right as a number
            if right.eval() == 0:
                right = Num(gen_number(maxv) or 1)
        except Exception:
            right = Num(gen_number(maxv) or 1)
        try:
            if left.eval() >= right.eval():
                # try swap
                left, right = right, left
        except Exception:
            pass
    return Op(left, op, right)

# Deduplication using canonical keys

def expr_signature(e: Expr) -> str:
    return e.key()

# Generate multiple unique expressions

def generate_unique(n: int, maxv: int) -> List[Expr]:
    seen: Set[str] = set()
    res: List[Expr] = []
    attempts = 0
    while len(res) < n and attempts < n*200:
        attempts += 1
        ops = random.randint(0, 3)  # number of operators <=3
        e = gen_expr(ops, maxv)
        if count_ops(e) != ops:
            # skip inconsistent
            continue
        if not valid_expr(e):
            continue
        sig = expr_signature(e)
        if sig in seen:
            continue
        seen.add(sig)
        res.append(e)
    if len(res) < n:
        raise RuntimeError(f"无法在尝试次数内生成足够的不重复题目：需要 {n}，生成 {len(res)}")
    return res

# Formatting expressions as lines with =

def expr_line(e: Expr) -> str:
    return f"{e.to_string()} ="

# Evaluate and format answer

def format_answer(e: Expr) -> str:
    val = e.eval()
    return format_number(val)

# Grading: compare provided answers to computed ones

def grade(exfile: str, ansfile: str, outpath: str = 'Grade.txt') -> None:
    with open(exfile, 'r', encoding='utf-8') as f:
        exercises = [line.strip() for line in f if line.strip()]
    with open(ansfile, 'r', encoding='utf-8') as f:
        answers = [line.strip() for line in f if line.strip()]
    correct_idxs = []
    wrong_idxs = []
    for i, ex in enumerate(exercises):
        # ex is like "... ="
        expr_text = ex
        if '=' in ex:
            expr_text = ex.split('=')[0].strip()
        # Need to parse expression tokens (numbers, ops, parentheses)
        # We'll implement a simple tokenizer and evaluator that matches our generation rules
        try:
            computed = eval_expression_from_string(expr_text)
            computed_str = format_number(computed)
        except Exception as exc:
            computed_str = 'Error'
        given = answers[i] if i < len(answers) else ''
        if normalize_number_str(computed_str) == normalize_number_str(given):
            correct_idxs.append(i+1)
        else:
            wrong_idxs.append(i+1)
    with open(outpath, 'w', encoding='utf-8') as f:
        f.write(f"Correct: {len(correct_idxs)} ({', '.join(map(str, correct_idxs))})\n\n")
        f.write(f"Wrong: {len(wrong_idxs)} ({', '.join(map(str, wrong_idxs))})\n")
    print(f"Grading finished. Result saved to {outpath}")

# Very small parser to evaluate expression string consistent with generation
import re
token_re = re.compile(r"(\d+'\d+/\d+|\d+/\d+|\d+|[+\-*/()]|\s+)")

def tokenize(s: str) -> List[str]:
    toks = [t for t in token_re.findall(s) if not t.isspace()]
    return toks

# Shunting-yard to RPN
prec = {'+':1, '-':1, '*':2, '/':2}


def eval_expression_from_string(s: str) -> Fraction:
    tokens = tokenize(s)
    output: List[str] = []
    ops: List[str] = []
    for t in tokens:
        if re.match(r"^\d+('/\d+)?$", t) or '/' in t or "'" in t or t.isdigit():
            output.append(t)
        elif t in prec:
            while ops and ops[-1] in prec and prec[ops[-1]] >= prec[t]:
                output.append(ops.pop())
            ops.append(t)
        elif t == '(':
            ops.append(t)
        elif t == ')':
            while ops and ops[-1] != '(':
                output.append(ops.pop())
            if not ops:
                raise ValueError('Mismatched parentheses')
            ops.pop()
        else:
            raise ValueError('Unknown token '+t)
    while ops:
        if ops[-1] in '()':
            raise ValueError('Mismatched')
        output.append(ops.pop())
    # evaluate rpn
    stack: List[Fraction] = []
    for t in output:
        if t in prec:
            b = stack.pop(); a = stack.pop()
            if t == '+': stack.append(a+b)
            elif t == '-': stack.append(a-b)
            elif t == '*': stack.append(a*b)
            elif t == '/': stack.append(a/b)
        else:
            stack.append(Fraction(parse_number_token(t)))
    if len(stack) != 1:
        raise ValueError('Bad expression')
    return stack[0]


def normalize_number_str(s: str) -> str:
    # convert different representations to Fraction then compare
    try:
        f = parse_number_token(s)
        if isinstance(f, int):
            return str(f)
        return str(Fraction(f))
    except Exception:
        # fallback to strip
        return s.replace("\"", '').strip()

# CLI

def main(argv=None):
    parser = argparse.ArgumentParser(description='小学四则运算题目生成与批改')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('-n', type=int, help='生成题目个数')
    group.add_argument('-e', type=str, help='要批改的题目文件 Exercises.txt')
    parser.add_argument('-r', type=int, help='数值范围上限（不包含），必须与 -n 配合使用', default=None)
    parser.add_argument('-a', type=str, help='答案文件，用于批改')
    args = parser.parse_args(argv)

    if args.n is not None:
        if args.r is None:
            parser.error('-r 参数必须在生成模式下提供')
        if args.r <= 0:
            parser.error('-r 必须是正整数')
        n = args.n
        if n > 10000:
            parser.error('一次生成的题目数量不能超过10000')
        exs = generate_unique(n, args.r)
        exfile = os.path.join(os.getcwd(), 'Exercises.txt')
        ansfile = os.path.join(os.getcwd(), 'Answers.txt')
        with open(exfile, 'w', encoding='utf-8') as fe, open(ansfile, 'w', encoding='utf-8') as fa:
            for e in exs:
                fe.write(expr_line(e) + '\n')
                fa.write(format_answer(e) + '\n')
        print(f"Generated {n} exercises to {exfile} and answers to {ansfile}")
        return
    # grading mode
    if args.e and args.a:
        grade(args.e, args.a)
    else:
        parser.error('批改模式需要同时提供 -e 题目文件 和 -a 答案文件')

if __name__ == '__main__':
    main()
