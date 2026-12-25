---
title: "泛型返回类型推导：匹配、绑定与替换"
description: "从嵌套元组和泛型参数推导具体返回类型，采用不可变类型树，附 Java 与 Python 实现及可运行测试。"
socialTitle: "泛型返回类型推导：匹配与替换"
socialDescription: "不可变类型树上的三步单向类型推导：匹配、绑定与返回类型替换。"
lang: zh-CN
draft: false
---

## 题目

设计一个小型类型系统的表示方式，支持打印类型与函数签名，并根据实际参数的类型推导函数的具体返回类型。

一个类型要么是具名叶子类型，要么是由若干类型组成的元组：

```text
int
T1
[int,string]
[T1,[int,T2]]
```

一个函数由有序的参数类型列表和一个返回类型组成。例如：

```text
(T1,[int,T2]) -> [T2,T1]
```

使用实参类型 `(string,[int,float])` 调用该函数时，`T1` 绑定为 `string`，`T2` 绑定为 `float`，推导出的返回类型为 `[float,string]`。

输入是已经构造好的类型对象。为源码文本编写解析器，或者执行类似 `x = 5` 的赋值求值，属于另外的问题。本题只处理类型信息本身。

### 契约与边界条件

- 泛型名称定义为 `T` 后接零个或多个 ASCII 数字：`T`、`T1`、`T27` 都是泛型，而 `Tree`、`T_value`、`T1x` 是具体类型名。泛型名称区分大小写，`T01` 与 `T1` 视为不同泛型。
- 其余名称均为具体标识符。比较采用精确匹配：除非题目明确定义别名，否则 `str` 与 `string` 互不相同。不存在隐式转换、子类型关系或数值拓宽。
- 泛型可以绑定到具体叶子类型，也可以绑定到整棵嵌套元组。在同一次调用中，同一泛型的每一次出现都必须具有完全相同的结构类型。
- 实际参数类型必须是**具体类型（ground type）**：不能包含任何泛型，即便嵌套在元组内部也不允许。函数签名中则可以包含泛型。
- 元组严格保留顺序和长度。空元组 `[]` 是合法类型，它与零参数函数是不同的概念。元组宽度、参数个数和泛型数量都没有固定上限。
- 一次合法调用必须绑定返回类型中用到的每一个泛型。类型不匹配、返回类型中存在未绑定的泛型，或实参中包含非具体类型时，Java 返回 `null`，Python 返回 `None`。
- 构造函数拒绝格式非法的类型对象（例如同时带有名称和子节点的节点）。这与结构合法但和签名不匹配的类型不同。

上述契约同时支持不带编号的 `T` 和带编号的泛型。如果面试给出不同的泛型命名规则，只需修改类型模型里的判定逻辑，推导算法本身保持不变。

## 用不可变树表示类型

叶子节点保存名称，元组节点保存有序的子节点序列。两者的区分是显式的：叶子没有子节点序列，而空元组拥有一个空的子节点序列。

```text
[T1,[int,T2]]

tuple
  T1
  tuple
    int
    T2
```

打印直接顺应树结构：叶子打印名称；元组打印 `[`、以逗号分隔的子节点以及 `]`；函数打印圆括号内以逗号分隔的参数列表，后接 ` -> ` 与返回类型。

当泛型绑定到一个很大的元组时，不可变性尤其有用。绑定映射只需保存指向该元组的引用，返回结果也可以安全复用它，不需要做深拷贝。两份实现在构造时都会把子节点序列和参数序列防御性地拷贝进不可变容器。

类型格式化使用显式栈和单个输出缓冲区。如果递归地为每个父节点拼装新字符串，嵌套内容会被反复拷贝；把片段依次追加到同一个缓冲区即可避免这一开销。

## 核心算法：匹配、绑定、替换

每次推导调用都创建一个全新的哈希表，将泛型名称映射到具体的类型树。首先校验所有实参均为具体类型，然后把每个形参与对应实参逐一匹配。

匹配分为三种情况：

1. **泛型形参：** 首次出现时记录其对应的实参类型；再次出现时，将当前实参类型与已保存的绑定做结构比较。
2. **具体叶子：** 实参必须是同名叶子。
3. **元组形参：** 实参必须是长度相同的元组，再递归匹配对应的各个子节点。

所有形参都匹配通过后，遍历返回类型模板：具体叶子直接保留，泛型替换成已保存的绑定，元组则由替换后的子节点构造而成。如果遇到没有绑定的泛型，则无法确定具体返回类型，推导失败。

```mermaid
flowchart LR
    Inputs["函数签名 + 实参类型"] --> Match["匹配形参<br/>收集绑定"]
    Match --> Result["替换返回类型<br/>或报告失败"]
```

*绑定表仅属于单次调用，失败的调用不会残留状态影响下一次调用。*

### 示例演练

```text
Signature: (T1,T2,int,T1) -> [T1,T2]
Arguments: (int,char,int,int)
```

<div class="table-scroll" role="region" aria-label="泛型推导过程演练" tabindex="0">

| 位置 | 形参 | 实参 | 操作 |
| --- | --- | --- | --- |
| 第 1 位 | `T1` | `int` | 绑定 `T1 = int` |
| 第 2 位 | `T2` | `char` | 绑定 `T2 = char` |
| 第 3 位 | `int` | `int` | 具体类型匹配 |
| 第 4 位 | `T1` | `int` | 校验已有的 `T1 = int` 绑定 |
| 返回值 | `[T1,T2]` | 无 | 替换得到 `[int,char]` |

</div>

如果把最后一个实参改成 `char`，本次调用就会失败。在此时覆盖最初的绑定会抹掉前面形参已经施加的约束。

泛型也可以吸收整棵元组：

```text
Signature: (int,T1,[T2,int]) -> T1
Arguments: (int,[int,string],[float,int])
Bindings:  T1 = [int,string], T2 = float
Result:    [int,string]
```

对于 `(T) -> [T,T]` 传入实参 `[int,string]`，结果是 `[[int,string],[int,string]]`。元组里的子元素不是额外的函数参数，这里只有一个实参。

### 正确性说明

每完成一次成功的匹配，绑定表都满足截至目前检查过的所有约束。首次出现的泛型记录了该位置唯一可能的绑定；再次出现的泛型只有在同一个绑定依然匹配时才通过。具体叶子和元组形状直接校验，递归匹配元组子节点保持这一不变量。

因此，只要全部形参匹配成功，所有形参约束就同时成立。随后的替换阶段遍历返回模板的每个位置并严格套用这些绑定：若返回类型中的所有泛型都已绑定，就生成所需的具体类型；否则报告失败。

整个过程不需要搜索或回溯。由于实参都是具体类型，每个泛型首次出现时其绑定就唯一确定了。这属于单向类型匹配（one-way type matching）。如果允许等式两边都出现未知泛型，就需要引入变量间绑定与递归约束的额外规则。

## Java 实现

保存为 `GenericTypeInference.java`，使用 Java 17 或更高版本运行。推导类包含三个核心方法：`infer`、`match` 和 `substitute`，其余代码属于不可变类型/函数模型或可运行测试。

```java
import java.util.*;

public class GenericTypeInference {
    public record Type(String name, List<Type> children) {
        public Type {
            if ((name == null) == (children == null)) {
                throw new IllegalArgumentException("Provide a name or children, exclusively");
            }
            if (name != null && !name.matches("[A-Za-z_][A-Za-z0-9_]*")) {
                throw new IllegalArgumentException("Invalid type name");
            }
            if (children != null) children = List.copyOf(children);
        }

        public static Type leaf(String name) {
            return new Type(Objects.requireNonNull(name), null);
        }

        public static Type tuple(Type... children) {
            return new Type(null, Arrays.asList(children));
        }

        public boolean isGeneric() {
            return name != null && name.matches("T[0-9]*");
        }

        @Override
        public String toString() {
            StringBuilder output = new StringBuilder();
            Deque<Object> pending = new ArrayDeque<>();
            pending.push(this);
            while (!pending.isEmpty()) {
                Object item = pending.pop();
                if (item instanceof String token) {
                    output.append(token);
                } else {
                    Type node = (Type) item;
                    if (node.name != null) {
                        output.append(node.name);
                    } else {
                        pending.push("]");
                        for (int i = node.children.size() - 1; i >= 0; i--) {
                            pending.push(node.children.get(i));
                            if (i > 0) pending.push(",");
                        }
                        pending.push("[");
                    }
                }
            }
            return output.toString();
        }
    }

    public record Function(List<Type> parameters, Type result) {
        public Function {
            parameters = List.copyOf(parameters);
            Objects.requireNonNull(result);
        }

        @Override
        public String toString() {
            StringJoiner args = new StringJoiner(",", "(", ")");
            for (Type parameter : parameters) args.add(parameter.toString());
            return args + " -> " + result;
        }
    }

    public Type infer(Function function, List<Type> actual) {
        Objects.requireNonNull(function);
        Objects.requireNonNull(actual);
        if (function.parameters.size() != actual.size()) return null;

        // Validate every actual subtree, including those absorbed by a generic.
        Deque<Type> pending = new ArrayDeque<>(actual);
        while (!pending.isEmpty()) {
            Type node = pending.pop();
            if (node.isGeneric()) return null;
            if (node.children != null) pending.addAll(node.children);
        }

        // Bindings are local, so calls cannot contaminate one another.
        Map<String, Type> bindings = new HashMap<>();
        for (int i = 0; i < actual.size(); i++) {
            if (!match(function.parameters.get(i), actual.get(i), bindings)) return null;
        }
        return substitute(function.result, bindings);
    }

    private boolean match(Type expected, Type actual, Map<String, Type> bindings) {
        if (expected.isGeneric()) {
            Type bound = bindings.get(expected.name);
            if (bound == null) {
                bindings.put(expected.name, actual);
                return true;
            }
            // The saved binding is ground, so this checks structural equality.
            return match(bound, actual, bindings);
        }
        if (expected.name != null) return expected.name.equals(actual.name);
        if (actual.children == null || expected.children.size() != actual.children.size()) {
            return false;
        }
        for (int i = 0; i < expected.children.size(); i++) {
            if (!match(expected.children.get(i), actual.children.get(i), bindings)) return false;
        }
        return true;
    }

    private Type substitute(Type node, Map<String, Type> bindings) {
        if (node.isGeneric()) return bindings.get(node.name);
        if (node.name != null) return node;
        List<Type> children = new ArrayList<>();
        for (Type child : node.children) {
            Type resolved = substitute(child, bindings);
            if (resolved == null) return null;
            children.add(resolved);
        }
        return new Type(null, children);
    }

    public static void main(String[] args) {
        GenericTypeInference solver = new GenericTypeInference();
        Type integer = Type.leaf("int"), character = Type.leaf("char");
        Type string = Type.leaf("string"), decimal = Type.leaf("float");
        Type t = Type.leaf("T"), t1 = Type.leaf("T1"), t2 = Type.leaf("T2");

        // Test 1: Print the nested type model and its complete function signature.
        Function nested = new Function(
                List.of(t1, Type.tuple(integer, t2)), Type.tuple(t2, t1));
        System.out.println("Type: " + Type.tuple(t1, Type.tuple(integer, t2)));
        System.out.println("Function: " + nested);

        // Test 2: Bind two generics and verify a repeated occurrence.
        Function repeated = new Function(List.of(t1, t2, integer, t1), Type.tuple(t1, t2));
        System.out.println("Basic: " + solver.infer(repeated,
                List.of(integer, character, integer, integer)));

        // Test 3: The final argument conflicts with the earlier T1 binding.
        System.out.println("Conflict: " + solver.infer(repeated,
                List.of(integer, character, integer, character)));

        // Test 4: A generic can bind to an entire tuple, including nested children.
        Function tupleResult = new Function(
                List.of(integer, t1, Type.tuple(t2, integer)), t1);
        System.out.println("Tuple binding: " + solver.infer(tupleResult,
                List.of(integer, Type.tuple(integer, string), Type.tuple(decimal, integer))));

        // Test 5: Infer through nested tuples and reorder the bindings in the result.
        System.out.println("Nested: " + solver.infer(nested,
                List.of(string, Type.tuple(integer, decimal))));

        // Test 6: Bare T is generic, and both output positions reuse its immutable binding.
        Function duplicate = new Function(List.of(t), Type.tuple(t, t));
        System.out.println("Bare T: " + solver.infer(duplicate,
                List.of(Type.tuple(integer, string))));

        // Test 7: A concrete leaf mismatch and a tuple-length mismatch both fail.
        System.out.println("Concrete mismatch: " + solver.infer(
                new Function(List.of(integer), integer), List.of(string)));
        System.out.println("Tuple arity: " + solver.infer(
                new Function(List.of(Type.tuple(t1, integer)), t1),
                List.of(Type.tuple(string, integer, decimal))));

        // Test 8: Missing arguments and unbound return generics are rejected.
        System.out.println("Argument count: " + solver.infer(repeated, List.of(integer)));
        System.out.println("Unbound return: " + solver.infer(
                new Function(List.of(integer), Type.tuple(integer, t1)), List.of(integer)));

        // Test 9: Empty tuples and zero-argument functions have distinct valid forms.
        System.out.println("Empty tuple: " + solver.infer(duplicate, List.of(Type.tuple())));
        System.out.println("No arguments: " + solver.infer(
                new Function(List.of(), Type.tuple(integer, string)), List.of()));

        // Test 10: Tree is concrete, while a generic hidden in an actual tuple is invalid.
        Type tree = Type.leaf("Tree");
        System.out.println("Concrete T prefix: " + solver.infer(
                new Function(List.of(tree), tree), List.of(tree)));
        System.out.println("Non-ground argument: " + solver.infer(
                duplicate, List.of(Type.tuple(integer, t2))));

        // Test 11: A new call starts with fresh bindings, even after previous failures.
        System.out.println("Fresh call: " + solver.infer(repeated,
                List.of(decimal, string, integer, decimal)));
    }
}
```

## Python 实现

Python 版本需要 Python 3.9 或更高版本，同样包含三个核心方法。失败时返回 `None`，打印测试结果时拼写为 `null`，以保证两份程序的预期输出完全一致。

```python
from dataclasses import dataclass
import re
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Type:
    name: Optional[str] = None
    children: Optional[Tuple["Type", ...]] = None

    def __post_init__(self):
        if (self.name is None) == (self.children is None):
            raise ValueError("Provide a name or children, exclusively")
        if self.name is not None:
            if not isinstance(self.name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", self.name):
                raise ValueError("Invalid type name")
        else:
            children = tuple(self.children)
            if not all(isinstance(child, Type) for child in children):
                raise ValueError("Children must be types")
            object.__setattr__(self, "children", children)

    @staticmethod
    def leaf(name: str) -> "Type":
        if name is None:
            raise ValueError("A leaf needs a name")
        return Type(name=name)

    @staticmethod
    def tuple(*children: "Type") -> "Type":
        return Type(children=children)

    def is_generic(self) -> bool:
        return self.name is not None and re.fullmatch(r"T[0-9]*", self.name) is not None

    def __str__(self) -> str:
        output, pending = [], [self]
        while pending:
            item = pending.pop()
            if isinstance(item, str):
                output.append(item)
            elif item.name is not None:
                output.append(item.name)
            else:
                pending.append("]")
                for index in range(len(item.children) - 1, -1, -1):
                    pending.append(item.children[index])
                    if index > 0:
                        pending.append(",")
                pending.append("[")
        return "".join(output)


@dataclass(frozen=True)
class Function:
    parameters: Tuple[Type, ...]
    result: Type

    def __post_init__(self):
        parameters = tuple(self.parameters)
        if not all(isinstance(item, Type) for item in parameters) or not isinstance(self.result, Type):
            raise ValueError("Parameters and result must be types")
        object.__setattr__(self, "parameters", parameters)

    def __str__(self) -> str:
        return "(" + ",".join(str(item) for item in self.parameters) + ") -> " + str(self.result)


class GenericTypeInference:
    def infer(self, function: Function, actual: List[Type]) -> Optional[Type]:
        if len(function.parameters) != len(actual):
            return None

        # Validate every actual subtree, including those absorbed by a generic.
        pending = list(actual)
        while pending:
            node = pending.pop()
            if node.is_generic():
                return None
            if node.children is not None:
                pending.extend(node.children)

        # Bindings are local, so calls cannot contaminate one another.
        bindings: Dict[str, Type] = {}
        for expected, argument in zip(function.parameters, actual):
            if not self.match(expected, argument, bindings):
                return None
        return self.substitute(function.result, bindings)

    def match(self, expected: Type, actual: Type, bindings: Dict[str, Type]) -> bool:
        if expected.is_generic():
            bound = bindings.get(expected.name)
            if bound is None:
                bindings[expected.name] = actual
                return True
            # The saved binding is ground, so this checks structural equality.
            return self.match(bound, actual, bindings)
        if expected.name is not None:
            return expected.name == actual.name
        if actual.children is None or len(expected.children) != len(actual.children):
            return False
        return all(self.match(left, right, bindings)
                   for left, right in zip(expected.children, actual.children))

    def substitute(self, node: Type, bindings: Dict[str, Type]) -> Optional[Type]:
        if node.is_generic():
            return bindings.get(node.name)
        if node.name is not None:
            return node
        children = []
        for child in node.children:
            resolved = self.substitute(child, bindings)
            if resolved is None:
                return None
            children.append(resolved)
        return Type(children=tuple(children))


def main():
    solver = GenericTypeInference()
    integer, character = Type.leaf("int"), Type.leaf("char")
    string, decimal = Type.leaf("string"), Type.leaf("float")
    t, t1, t2 = Type.leaf("T"), Type.leaf("T1"), Type.leaf("T2")
    cases = []

    # Test 1: Print the nested type model and its complete function signature.
    nested = Function((t1, Type.tuple(integer, t2)), Type.tuple(t2, t1))
    print("Type:", Type.tuple(t1, Type.tuple(integer, t2)))
    print("Function:", nested)

    # Test 2: Bind two generics and verify a repeated occurrence.
    repeated = Function((t1, t2, integer, t1), Type.tuple(t1, t2))
    cases.append(("Basic", solver.infer(repeated, [integer, character, integer, integer])))

    # Test 3: The final argument conflicts with the earlier T1 binding.
    cases.append(("Conflict", solver.infer(repeated, [integer, character, integer, character])))

    # Test 4: A generic can bind to an entire tuple, including nested children.
    tuple_result = Function((integer, t1, Type.tuple(t2, integer)), t1)
    cases.append(("Tuple binding", solver.infer(tuple_result,
                  [integer, Type.tuple(integer, string), Type.tuple(decimal, integer)])))

    # Test 5: Infer through nested tuples and reorder the bindings in the result.
    cases.append(("Nested", solver.infer(nested, [string, Type.tuple(integer, decimal)])))

    # Test 6: Bare T is generic, and both output positions reuse its immutable binding.
    duplicate = Function((t,), Type.tuple(t, t))
    cases.append(("Bare T", solver.infer(duplicate, [Type.tuple(integer, string)])))

    # Test 7: A concrete leaf mismatch and a tuple-length mismatch both fail.
    cases.append(("Concrete mismatch", solver.infer(Function((integer,), integer), [string])))
    cases.append(("Tuple arity", solver.infer(Function((Type.tuple(t1, integer),), t1),
                  [Type.tuple(string, integer, decimal)])))

    # Test 8: Missing arguments and unbound return generics are rejected.
    cases.append(("Argument count", solver.infer(repeated, [integer])))
    cases.append(("Unbound return", solver.infer(
                  Function((integer,), Type.tuple(integer, t1)), [integer])))

    # Test 9: Empty tuples and zero-argument functions have distinct valid forms.
    cases.append(("Empty tuple", solver.infer(duplicate, [Type.tuple()])))
    cases.append(("No arguments", solver.infer(Function((), Type.tuple(integer, string)), [])))

    # Test 10: Tree is concrete, while a generic hidden in an actual tuple is invalid.
    tree = Type.leaf("Tree")
    cases.append(("Concrete T prefix", solver.infer(Function((tree,), tree), [tree])))
    cases.append(("Non-ground argument", solver.infer(duplicate, [Type.tuple(integer, t2)])))

    # Test 11: A new call starts with fresh bindings, even after previous failures.
    cases.append(("Fresh call", solver.infer(repeated, [decimal, string, integer, decimal])))

    for label, result in cases:
        print(label + ": " + ("null" if result is None else str(result)))


if __name__ == "__main__":
    main()
```

## 预期输出

两份完整程序都会打印：

```text
Type: [T1,[int,T2]]
Function: (T1,[int,T2]) -> [T2,T1]
Basic: [int,char]
Conflict: null
Tuple binding: [int,string]
Nested: [float,string]
Bare T: [[int,string],[int,string]]
Concrete mismatch: null
Tuple arity: null
Argument count: null
Unbound return: null
Empty tuple: [[],[]]
No arguments: [int,string]
Concrete T prefix: Tree
Non-ground argument: null
Fresh call: [float,string]
```

## 复杂度分析

设 `P` 为形参类型树的总规模，`A` 为实参类型树的总规模，`R` 为返回模板的规模，`G` 为本次调用中绑定的不同泛型数。按节点出现次数及子引用计规模，并在该分析中将短标识符操作与哈希表操作视为常数时间。

**推导的期望时间为 `O(P + A + R)`。** 具体类型校验扫描一次实参树。形参匹配沿对应的树节点同步推进；遇到重复泛型时，结构比较只遍历当前实参子树，不会反复重扫之前的实参。返回替换访问一次返回模板，并直接复用已经不可变的绑定子树。

就输入总规模而言，这已达到最坏情况最优：不匹配可能发生在最深层的最后一个元素，未绑定泛型也可能出现在返回模板的最后一个位置。某些调用当然会提前失败退出。如果标识符任意长，还需计入字符比较开销，上述界限并不把超长字符串比较当作零成本。

**额外空间为 `O(A + G + R + H)`**（不含已有输入树），其中 `H` 为最大遍历深度。具体类型校验使用的显式栈在宽元组或大量参数下可能容纳 `O(A)` 个待查节点；绑定表存放 `O(G)` 个引用；替换最多分配 `O(R)` 个新元组节点及子引用；递归匹配和替换占用 `O(H)` 调用栈空间。在校验重复泛型绑定时，遍历会深入实参子树，即便形参本身只是一个泛型叶子，因此 `H` 也包含实参树的深度。

返回的类型结构会共享已绑定的子树。即使返回模板多次重复 `T`，推导过程也不会每次深拷贝整个绑定。但打印仍必须输出每一次出现：若展开后的文本结果长度为 `L` 个字符，格式化耗费 `O(L)` 时间以及 `O(L)` 额外空间用于输出缓冲和待处理标记。如果只按共享对象个数估计复杂度，就会遗漏这一展开开销。

## 面试中需要讲清的细节

<div class="table-scroll" role="region" aria-label="类型推导边界情况" tabindex="0">

| 场景 | 本契约下的行为 | 原因 |
| --- | --- | --- |
| `(T,T)` 传入两个分别构造但内容相同的元组 | 成功 | 比较的是结构相等，而非对象引用同一 |
| 元组形参配叶子实参，或反过来 | 失败 | 两者结构形状不同 |
| `(T) -> []` 传入具体实参 | 成功 | 返回类型不含未解析的泛型 |
| `() -> T` 传入空实参列表 | 失败 | 没有任何信息可以确定 `T` |
| 实参元组内部嵌套了泛型 | 失败 | 本契约要求实参必须全部具体 |
| `(int) -> float` 传入实参 `int` | 返回 `float` | 声明的返回类型不必与形参相同 |
| 同一个求解器实例连续处理多次调用 | 结果相互独立 | 每次调用都会创建全新的绑定表 |

</div>

面试官也可能允许未绑定的泛型保留在返回结果中。这属于部分推导契约：返回未完全求值的类型表达式，而不是视作失败。如果实参和形参两边都可以包含未知泛型并互相约束，就需要采用合一算法（unification），并在接受类似 `T = [T]` 的绑定前加入出现检查（occurs check）。

匹配和替换代码采用递归写法，使树遍历保持清晰可读。嵌套深度不依赖示例里的数字，但仍受限于运行时栈深。如果面对恶意构造的超深输入，也可以把这两个操作改写成显式栈帧；格式化器和具体类型校验器已经使用了显式栈。
