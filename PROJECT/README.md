# Проект Funny → JVM

Компилятор берёт исходник Funny, проверяет его средствами HW1–HW3,
строит и оптимизирует IR из HW4, затем записывает JVM-байт-код.
Каждый модуль порождает основной `public final` класс. Каждая функция
становится методом `public static` с исходным именем. В режиме POJO
компилятор добавляет классы для многозначных возвратов.

В проекте первое присваивание новому имени объявляет локальную переменную,
как в примерах курса. Тип определяется первым корректным присваиванием.
Объявления `uses`, в том числе с явным типом, также поддерживаются.
Чтение неизвестного имени даёт ошибку, параметры доступны только для чтения.

## Сборка и запуск

Нужны Python 3.10+ и JDK 11+. `java` и `javac` берутся из `JAVA_HOME`
или `PATH`. Команды выполняются из корня TVDSL-HW.

```powershell
python -m PROJECT.funnyjvm build PROJECT/examples/arrays_and_tuple.funny --out PROJECT/build
python -m PROJECT.funnyjvm run HW4/examples/good_loop.funny --args '[10]'
python -m PROJECT.funnyjvm run PROJECT/examples/arrays_and_tuple.funny --args '[[4,2,7]]'
python -m PROJECT.funnyjvm run PROJECT/examples/arrays_and_tuple.funny --function minmax --args '[[4,2,7]]'
python -m PROJECT.funnyjvm run PROJECT/examples/additional/reverse.txt --args '[[1,2,3],3]'
python -m PROJECT.funnyjvm run PROJECT/examples/additional/sqrt.txt --args '[2147483647]'
```

Команды `run` выведут `[55]`, `[[2,7,7],5]`, `[2,7]`, `[[3,2,1]]` и `[46340]`.
По умолчанию вызывается функция `main` из класса `FunnyModule`.
Параметр `--class Example` меняет имя класса. Флаг `--no-opt` передаёт
кодогенератору IR до оптимизаций.

`build` записывает класс модуля и классы среды исполнения.
`run` собирает их во временном каталоге и запускает с `-Xverify:all`.
Выход `run` — JSON-список результатов в порядке объявления `returns`.
Например, `[12]` — одно число, `[[1,2]]` — один массив.

`javap` выводит сигнатуры и инструкции. `FunnyRunner` запускает собранный
класс и читает по одному аргументу из каждой строки.

```powershell
javap -c -s -classpath PROJECT/build FunnyModule
'4,2,7' | java -Xverify:all -cp PROJECT/build FunnyRunner FunnyModule minmax
```

Если `javap` доступен только через `JAVA_HOME`, команда в PowerShell имеет вид
`& "$env:JAVA_HOME/bin/javap" -c -s -classpath PROJECT/build FunnyModule`.

## ABI и генерация

| Результат Funny | Тип JVM |
| --- | --- |
| Одно число | `int` |
| Одно логическое значение | `boolean` |
| Один `int[]` или `array<int>` | `ImmutableIntArray` |
| Один `array<bool>` | `ImmutableBoolArray` |
| Несколько чисел | `int[]` в порядке `returns` |
| Несколько результатов, среди которых есть `bool` или массив | `Object[]` с упаковкой чисел в `Integer`, логических значений в `Boolean` |

Таблица описывает ABI по умолчанию. С флагом `--tuple-pojo` функция с
несколькими результатами возвращает объект с типизированными полями.

В `runtime/` лежит реализация `ImmutableIntArray` с тем же интерфейсом,
что и у рантайма курса. Присваивание именованной переменной массива
копирует элементы. Обновление вызывает `with` и сохраняет новый массив
в переменной. Входной массив сохраняет прежние элементы.
[Официальный рантайм курса](https://github.com/nsu-fit/TVDSL/blob/9fd094e0ed1fc3bfb15254fe308c7d97e9493719/project/runtime/funny-runtime.jar)

`funnyjvm/backend.py` переводит инструкции HW4 в операции со стеком JVM.
На границах базовых блоков стек пуст. Параметры и используемые значения
IR получают локальные слоты. Раскраска HW4 остаётся доступной в анализе
IR, слоты в этом бэкенде назначаются отдельно по именам. Вызовы генерируются
через `invokestatic`, включая вызовы вперёд и рекурсию. Класс записывается
напрямую в версии формата 49.0, где JVM проверяет переходы выводом типов
без `StackMapTable`. См. [формат класса JVM](https://docs.oracle.com/javase/specs/jvms/se25/html/jvms-4.html#jvms-4.10).
`javac` собирает только Java-классы среды исполнения.

## Расширение массива

При каждом вызове локальные и возвращаемые массивы начинаются с `[]`.
Это касается и локальных переменных с выведенным типом. В промежуточном
коде `empty_array` задаёт это начальное значение, а `set_grow` вызывает
`with`. Запись по индексу `i` доводит длину до `i + 1`, если индекс
лежит за прежним концом массива. Между прежним концом и новым элементом
появляются нули, а в `array<bool>` — значения `false`.

```powershell
python -m PROJECT.funnyjvm run PROJECT/tests/course/original/step07/growarray.funny --function growarray
```

Результат `growarray` имеет вид `[[42,0,0,17]]`.
[Актуальное условие проекта](https://github.com/nsu-fit/TVDSL/blob/9fd094e0ed1fc3bfb15254fe308c7d97e9493719/project/project_spec.md)

## Логический тип и массивы

`bool` можно объявить у параметра, результата и переменной в `uses`.
Тип переменной без аннотации выводится из присваивания. Например,
`ok = n > 0;` определяет `ok` как `bool`, после чего его можно использовать
в `if (ok)`, передать в функцию или вернуть из неё. Операции `and`, `or`,
`not`, импликация и сравнения `==` и `!=` работают с логическими значениями.
Индекс массива имеет тип `int`.

Для `array<T>` поддержаны элементы `int` и `bool`. `array<int>` и `int[]`
обозначают один тип. Чтение возвращает элемент типа `T`, а обновление
принимает элемент того же типа и создаёт новый массив. В JVM `bool` имеет
дескриптор `Z`, а массив логических значений хранится в `ImmutableBoolArray`.
В JSON-аргументах логические значения записываются как `true` и `false`.

## Многозначный возврат через POJO

`--tuple-pojo` включается в `build` и `run`. Для каждой функции с несколькими
результатами создаётся класс с именем вида `Bonus$Tuple$triple`. Поля
`public final` получают имена и типы из `returns`. Возвращающая функция
вызывает конструктор, а при присваивании кортежа вызывающий метод читает поля
через `getfield` в порядке `returns`.

```powershell
python -m PROJECT.funnyjvm build PROJECT/examples/types_and_tuple.funny --class Bonus --out PROJECT/build --tuple-pojo
javap -s -classpath PROJECT/build 'Bonus$Tuple$triple'
python -m PROJECT.funnyjvm run PROJECT/examples/types_and_tuple.funny --function triple --args '[[4,2],[true,false],true]' --tuple-pojo
python -m PROJECT.funnyjvm run PROJECT/examples/types_and_tuple.funny --args '[[4,2],[true,false],true]' --tuple-pojo
```

`triple` вернёт `[2,true,[false,false]]`. Функция `main` вызывает её,
распаковывает три поля и возвращает `[true]`. Формат вывода `run`
одинаков для обоих вариантов ABI.

## Диагностика и ограничения

Ошибки исходника приходят из HW1–HW3 с позицией. Деление на ноль,
чтение за границами массива и запись по отрицательному индексу бросают
обычные исключения JVM. Запись по индексу `2147483647` требует длины
за пределом JVM и вызывает `OutOfMemoryError`. Чтение
неинициализированной скалярной переменной вызывает `IllegalStateException`
с именем и позицией.
Код завершения 1 означает ошибку исходника или исполнения,
код 2 — ошибку запуска, файлов или аргументов команды.

Контракты, инварианты, формулы и `assert/assume` проходят проверку типов.
Для генерации применяются ограничения JVM на число параметров, слотов
и размер метода.

## Проверки assert и assume на JVM

`--runtime-asserts` работает в командах `run` и `build`. Если условие
ложно, JVM бросает `AssertionError`, а `run` печатает вид проверки и её
позицию в исходнике. В примере `assert` проверяет первый элемент непустого
массива, а `assume` проверяет, что второй аргумент неотрицателен.

```powershell
python -m PROJECT.funnyjvm run PROJECT/examples/runtime_asserts.funny --runtime-asserts --args '[[3],4]'
python -m PROJECT.funnyjvm run PROJECT/examples/runtime_asserts.funny --runtime-asserts --args '[[],4]'
python -m PROJECT.funnyjvm run PROJECT/examples/runtime_asserts.funny --runtime-asserts --args '[[3],-1]'
python -m PROJECT.funnyjvm run PROJECT/examples/runtime_asserts.funny --args '[[3],-1]'
```

Результаты по порядку — `[5]`, `assertion_failed` на строке 4,
`assumption_failed` на строке 5 и `[0]`. Без флага предикаты этих
операторов пропускаются. Флаг поддерживает арифметику, чтение массивов,
логические операции и вызовы формул. Квантор внутри исполняемой проверки
вызывает диагностику при сборке. `requires`, `ensures` и `invariant`
проверяются при анализе программы.

## Проверка оптимизаций через Z3

Команда `validate` принимает JSON с двумя блоками IR, `before` и `after`,
и списком общих входных регистров `inputs`. Поддерживаются целые числа,
копирование, арифметика и завершающий `return`. Z3 ищет вход, на котором
результаты различаются или только один блок делит на ноль.

```powershell
python -m pip install z3-solver
python -m PROJECT.funnyjvm validate PROJECT/examples/translation/add_zero.json
python -m PROJECT.funnyjvm validate PROJECT/examples/translation/multiply_one.json
python -m PROJECT.funnyjvm validate PROJECT/examples/translation/bad_divide_zero.json --smt-out "$env:TEMP/divide.smt2"
```

Первые две команды `validate` дают `unsat` и код 0. Последняя даёт
`sat`, код 1 и вход `{"v:x": 0}`. На нуле исходный блок `0 / x`
вызывает исключение, а упрощённый возвращает 0. Каталог для `--smt-out`
должен существовать. Статус `unknown` и ошибки запуска дают код 2.
См. [Z3 для Python](https://github.com/Z3Prover/z3#python) и
[32-битные векторы в SMT-LIB](https://smt-lib.org/logics-all.shtml#QF_BV).

## Доказательство контрактов через WP и Z3

`verify` проверяет типизированное дерево программы. Генератор идёт от
`ensures` к началу тела и вычисляет условия, при которых гарантировано
постусловие. Присваивание подставляет новое значение, `if` проверяет
обе ветви под своими условиями, `assert` требует истинности предиката.
`assume` ограничивает рассматриваемые состояния. У цикла проверяются
инвариант при входе, его сохранение за итерацию и требование после выхода.
При вызове функции проверяется её `requires`, затем используются её
гарантии из `ensures`. Если `ensures` опущен, проверяется безопасность
вычислений и присваивание всех результатов.

`int` моделируется 32-битным вектором со знаковыми сравнениями, `bool` —
логическим значением. У массива есть длина и SMT-массив элементов.
Чтение через `select` проверяет границы. При записи через `store`
модель обновляет длину и учитывает нули или `false` в новых позициях.
Деление требует ненулевого делителя. [Programming Z3](https://theory.stanford.edu/~nikolaj/programmingz3.html)

```powershell
python -m pip install z3-solver
python -m PROJECT.funnyjvm verify PROJECT/examples/verification/good_loop.funny --smt-out "$env:TEMP/loop.smt2"
python -m PROJECT.funnyjvm verify PROJECT/examples/verification/bad_post.funny
$examples = @(Get-ChildItem PROJECT/examples/verification/*.funny | ForEach-Object FullName)
python -m PROJECT.funnyjvm verify @examples
```

`unsat` означает, что Z3 не нашёл нарушения условий, код выхода 0.
`sat` даёт модель и код 1. Для `bad_post.funny` это `{"x": false}`.
Для цикла модель может указывать на недостаточный инвариант. Статус
`unknown` даёт код 2, в том числе при превышении лимита `--timeout`
в миллисекундах. С `--smt-out` для одного файла сохраняется общий запрос
на нарушение хотя бы одного условия. В папке шесть демонстраций, по три
с каждым ожидаемым результатом.

Доказательство относится к частичной корректности. Постусловие должно
выполняться при возврате, завершение циклов и рекурсии отдельно не проверяется.
Формулы в предикатах разворачиваются по определению. `verify` поддерживает
вызовы обычных функций в теле и отклоняет их в предикатах, где допустимы
`length` и нерекурсивные формулы.

## Тесты

```powershell
python -m unittest discover -s PROJECT/tests -v
python -m unittest discover -s PROJECT/tests -p test_course_examples.py -v
python -m unittest discover -s PROJECT/tests -p test_additional_examples.py -v
```

Тесты сравнивают результаты IR и JVM до и после оптимизации, проверяют
диагностику, сигнатуры методов, длинные переходы и широкие слоты JVM.
Для POJO проверяются возвраты с двумя и тремя полями. Тесты с решателем
требуют `z3-solver` и проверяют в том числе экспорт SMT-LIB.

Набор включает эталоны HW4 и 43 программы курса. Для
`good_while_nested.funny` ожидается `readonly_assignment`, поскольку
программа присваивает значение параметру. [Тесты на исходниках курса](tests/course/README.md)
