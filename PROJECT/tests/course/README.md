# Примеры проекта TVDSL

В `original/` лежат все 43 исходника из четырнадцати папок
`TVDSL/project/examples`. Файлы скопированы без изменения содержимого.
Ревизия и SHA256 каждого файла записаны в `source.json`, лицензия курса
сохранена в `LICENSE`.
[Исходники курса](https://github.com/nsu-fit/TVDSL/tree/9fd094e0ed1fc3bfb15254fe308c7d97e9493719/project/examples).

`cases.json` задаёт функцию, аргументы, результат или ожидаемую диагностику.
Для 24 вычислительных примеров результаты сверяются в IR и на JVM до и
после оптимизации. `growarray` проверяет расширение пустого массива и
заполнение пропусков нулями. `safe_div` также запускается с проверками
assert/assume. Для 18 файлов `bad_*` проверяется диагностика.

## Противоречие в good_while_nested

`step05/good_while_nested.funny` содержит `n = n - 1`, хотя n объявлен
параметром. ТЗ проекта прямо запрещает присваивать параметры. Для этого
исходного файла тест ожидает `readonly_assignment` с именем n.
[Требования к параметрам](https://github.com/nsu-fit/TVDSL/blob/9fd094e0ed1fc3bfb15254fe308c7d97e9493719/project/project_spec.md#целевая-платформа-и-abi-обязательные-требования).

## Запуск

```powershell
python -m unittest discover -s PROJECT/tests -p test_course_examples.py -v
```

Тест инвентаризации сверяет перечни файлов в `original/`, `cases.json`
и `source.json`, затем проверяет контрольные суммы.
