# Standalone SAR and Matrix variants

Freeze these XAUUSD M15 research configurations before replay. Keep the original Matrix-only configuration as a comparator. Each Matrix variant changes a single parameter. Use fourteen candles on each side of the swing instead of ten to test whether slower structure confirmation reduces false flips. Keep the original ten-candle swing and narrow the broker stop from 2.0 to 1.5 Wilder ATR14 to test whether size admission and smaller stops improve results. All other settings follow the frozen Matrix-only protocol.

The standalone SAR uses the previously recreated closed-bar SAR reversal with EMA200 alignment and ADX14 of at least 20. It exits on a raw reversal in SAR direction, with no BigBeluga filter. Use the same 2.0 ATR14 broker stop, eight-hour maximum, UTC flat time, and lot sizing as the original Matrix baseline. This exit is a local rule for the protected indicator.

Test both calendar 2025 and the available 2026 archive with the same $5,000 evaluation, native real ticks, independent cost replay, and 1.30 qualification threshold used in the first batch. Extend the 2026 cutoff through the last verified complete November UTC day while preserving the existing signals and costs. These are follow-up research trials designed after seeing the original results. No deployment or parameter promotion from this batch alone.
