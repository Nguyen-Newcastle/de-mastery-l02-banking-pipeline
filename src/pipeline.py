import argparse
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ('transaction_state', 'transaction_exceptions', 'quality_summary')

def build(input_path):
    con = duckdb.connect(':memory:')
    con.execute("SET TimeZone='UTC'")
    con.execute('CREATE TABLE raw_payment_events AS SELECT * FROM read_csv(?, header=true, all_varchar=true, nullstr=\'\')', [str(input_path)])
    try:
        for path in sorted((ROOT / 'sql').glob('*.sql')):
            con.execute(path.read_text())
        return con
    except Exception:
        con.close()
        raise

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, default=ROOT/'data/payment_events.csv')
    parser.add_argument('--output', type=Path, default=ROOT/'outputs')
    parser.add_argument('--inspect', action='store_true')
    args = parser.parse_args()
    con = build(args.input)
    try:
        if args.inspect:
            print(con.execute('SELECT COUNT(*) FROM raw_payment_events').fetchone())
            print(con.execute('DESCRIBE raw_payment_events').fetchall())
            return
        for name in OUTPUTS:
            con.execute(f'SELECT * FROM {name} LIMIT 0')
        args.output.mkdir(parents=True, exist_ok=True)
        for name in OUTPUTS:
            con.table(name).order('ALL').write_csv(str(args.output/f'{name}.csv'))
    finally:
        con.close()

if __name__ == '__main__':
    main()
