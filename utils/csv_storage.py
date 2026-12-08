import csv
from models.position import Position
from models.dependency import Dependency
from utils.validation import validate_formula

FIELDS = ['record_type', 'position', 'level', 'base_salary', 'bonus',
          'from_position', 'from_level', 'formula_salary', 'formula_bonus']


def save_state(path, controller):
    with open(path, 'w', encoding='utf-8-sig', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        for name, position in controller.positions.items():
            for level, data in enumerate(position.levels, 1):
                writer.writerow(dict(record_type='level', position=name, level=level, **data))
        for dep in controller.dependencies:
            writer.writerow(dict(record_type='dependency', position=dep.to_position,
                                 level=dep.to_level, from_position=dep.from_position,
                                 from_level=dep.from_level, formula_salary=dep.formula_salary,
                                 formula_bonus=dep.formula_bonus))


def load_state(path, controller):
    positions, dependencies, seen = {}, [], set()
    with open(path, encoding='utf-8-sig', newline='') as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != FIELDS:
            raise ValueError('Некоректна структура CSV.')
        for row in reader:
            name, level = row['position'], int(row['level'])
            if not name or not 1 <= level <= 4:
                raise ValueError('Некоректна посада або рівень.')
            source = row['from_position'] or None
            source_level = int(row['from_level']) if row['from_level'] else None
            if source_level is not None and not 1 <= source_level <= 4:
                raise ValueError('Некоректний рівень залежності.')
            salary, bonus = row['formula_salary'], row['formula_bonus']
            for formula in (salary, bonus):
                if formula and not validate_formula(formula)[0]:
                    raise ValueError('Некоректна формула.')
            if row['record_type'] == 'level':
                if (name, level) in seen:
                    raise ValueError('Повторний рівень у CSV.')
                seen.add((name, level))
                if name not in positions:
                    positions[name] = Position(name)
                positions[name].levels[level - 1] = dict(
                    base_salary=float(row['base_salary']), bonus=float(row['bonus']),
                    from_position=source, from_level=source_level,
                    formula_salary=salary, formula_bonus=bonus)
            elif row['record_type'] == 'dependency':
                if not source or source_level is None or not salary or not bonus:
                    raise ValueError('Неповна залежність.')
                dependencies.append(Dependency(source, source_level, name, level, salary, bonus))
            else:
                raise ValueError('Невідомий тип запису.')
    if len(seen) != 4 * len(positions):
        raise ValueError('Не всі рівні посад присутні у CSV.')
    for dep in dependencies:
        if dep.from_position not in positions or dep.to_position not in positions:
            raise ValueError('Залежність посилається на відсутню посаду.')
    controller.positions = positions
    controller.dependencies = dependencies
