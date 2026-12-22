
# SMC V3.5 Scanner

A forward-looking Smart Money Concepts signal scanner.
This project identifies setups; it does not place trades.

## Strategy rules
- Instruments: GBPUSD, EURUSD, USDJPY, AUDUSD, USDCAD
- Timeframe: M15
- Three-candle FVG
- Candle 3 close must be inside candle 2 range
- Minimum FVG size: 7 pips
- Pivot confirmation: 3 candles left / 3 candles right
- BOS requires candle close beyond the last confirmed structural swing
- Liquidity priority: Equal Highs/Lows, then Swing Highs/Lows
- Sweep requires wick through the level and close back across it
- Entry signal: 50% retracement of the same FVG
- Strict wick-based FVG invalidation
- Risk/reward target reference: 2R

## Important
This is a research scanner, not an execution system.
Yahoo Finance FX data is indicative and does not provide reliable executable
bid/ask prices. Spread, commission, slippage and broker data must be tested
before any live trading decision.

## Run
Install dependencies:

    pip install -r requirements.txt

Then put OHLC CSV files in `DATA/` using names such as:

    GBPUSD_Final.csv
    EURUSD_Final.csv
    USDJPY_Final.csv
    AUDUSD_Final.csv
    USDCAD_Final.csv

Run:

    python run_scan.py

Reports are saved in `REPORTS/`.
