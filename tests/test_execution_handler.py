"""
Tests for order execution critical paths.

These tests verify the fixes for known production issues:
- HIGH-6: Price refresh on retry (fixed)
- CRIT-1: Duplicate position prevention
- Threshold scaling
- Margin checks
"""
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

import pytest
from src.core.execution_handler import ExecutionHandler, FIXED_LOT_SIZE, MAX_TOTAL_VOLUME
from src.core import ops
from src.core.sizing_ladder import SizingLadder



class TestOrderRetryLogic:
    """Tests for the 3-attempt retry mechanism."""

    @patch('src.core.execution_handler.mt5')
    def test_price_refreshed_on_each_retry(self, mock_mt5):
        """
        HIGH-6 fix verification: Price must be refreshed on every retry attempt.

        Regression: Previously used stale price on retries, causing requote failures.
        """
        handler = ExecutionHandler()

        # BUG-002 fix: account_info must return a real balance, not a MagicMock
        mock_mt5.account_info.return_value = Mock(balance=150.0)

        # BUG-004 fix: TRADE_RETCODE_DONE must be set so the comparison works
        mock_mt5.TRADE_RETCODE_DONE = 10009

        # Mock: first attempt fails, second succeeds
        mock_mt5.symbol_info_tick.side_effect = [
            Mock(ask=4300.0, bid=4299.5),  # First attempt
            Mock(ask=4300.5, bid=4300.0),  # Second attempt (price moved)
        ]

        mock_mt5.order_send.side_effect = [
            Mock(retcode=10004),              # TRADE_RETCODE_REQUOTE
            Mock(retcode=10009, order=12345), # TRADE_RETCODE_DONE
        ]

        mock_mt5.ORDER_TYPE_BUY = 0
        mock_mt5.positions_get.return_value = []

        result = handler.send_order(
            signal=0,  # BUY
            price=4300.0,
            sl=4290.0,
            tp=4310.0,
            strategy_name="TEST",
            magic=9999,
            lot_size=0.01,
        )

        assert result is not None
        assert mock_mt5.symbol_info_tick.call_count == 2
        assert mock_mt5.order_send.call_count == 2
        assert mock_mt5.order_send.call_args_list[1].args[0]["price"] == 4300.5

    @pytest.mark.parametrize("retcode", [None, 10008, 10010, 10012, 10031, 99999, ConnectionError])
    @patch('src.core.execution_handler.mt5')
    def test_unresolved_outcome_blocks_future_submissions(self, mock_mt5, retcode):
        handler = ExecutionHandler()
        mock_mt5.account_info.return_value = Mock(balance=150.0)
        mock_mt5.TRADE_RETCODE_DONE = 10009
        mock_mt5.ORDER_TYPE_BUY = 0
        mock_mt5.positions_get.return_value = []
        mock_mt5.symbol_info_tick.return_value = Mock(ask=4300.0, bid=4299.5)
        if retcode is ConnectionError:
            mock_mt5.order_send.side_effect = retcode
        else:
            mock_mt5.order_send.return_value = None if retcode is None else Mock(retcode=retcode, order=12345)

        args = (0, 4300., 4290., 4310., "TEST", 9999, .01)
        assert handler.send_order(*args) is None
        assert handler.unreconciled_order
        assert ops.halt_status()["source"] == "mt5_order_outcome"
        assert ExecutionHandler().send_order(*args) is None
        assert mock_mt5.order_send.call_count == 1

    @pytest.mark.parametrize("mode", ["halt", "measure_only"])
    @patch('src.core.execution_handler.mt5')
    def test_mode_change_during_backoff_blocks_retry(self, mock_mt5, mode, monkeypatch):
        handler = ExecutionHandler()
        mock_mt5.account_info.return_value = Mock(balance=150.)
        mock_mt5.TRADE_RETCODE_DONE = 10009
        mock_mt5.ORDER_TYPE_BUY = 0
        mock_mt5.positions_get.return_value = []
        mock_mt5.symbol_info_tick.return_value = Mock(ask=4300., bid=4299.5)
        mock_mt5.order_send.return_value = Mock(retcode=10004, comment="Requote")

        def suspend_entries(_):
            if mode == "halt":
                ops.set_halt("operator stopped entries", "operator", notify=False)
            else:
                monkeypatch.setenv("ULTRA_MEASURE_ONLY", "1")

        with patch('src.core.execution_handler._time.sleep', side_effect=suspend_entries):
            assert handler.send_order(0, 4300., 4290., 4310., "TEST", 9999, .01) is None
        mock_mt5.order_send.assert_called_once()

    @pytest.mark.parametrize("clearance", ["operator", "deleted", "write_failed"])
    @patch('src.core.execution_handler.mt5')
    def test_only_audited_clear_allows_same_handler_to_resume(self, mock_mt5, clearance):
        handler = ExecutionHandler()
        mock_mt5.account_info.return_value = Mock(balance=150.)
        mock_mt5.TRADE_RETCODE_DONE = 10009
        mock_mt5.ORDER_TYPE_BUY = 0
        mock_mt5.positions_get.return_value = []
        mock_mt5.symbol_info_tick.return_value = Mock(ask=4300., bid=4299.5)

        mock_mt5.order_send.return_value = None
        args = (0, 4300., 4290., 4310., "TEST", 9999, .01)
        if clearance == "write_failed":
            with patch.object(ops.os, "replace", side_effect=OSError("write failed")):
                assert handler.send_order(*args) is None
        elif clearance == "operator":
            def halt_during_submission(_):
                ops.set_halt("halt during submission", "operator", notify=False)

            mock_mt5.order_send.side_effect = halt_during_submission
            assert handler.send_order(*args) is None
            mock_mt5.order_send.side_effect = None
            assert ops.halt_status()["previous_halt"]["source"] == "operator"
            assert handler.send_order(*args) is None
            assert ops.clear_halt("Checked orders, positions and deal history")
        else:
            assert handler.send_order(*args) is None
            Path(ops.HALT_FILE).unlink()

        assert ops.halt_status() is None
        mock_mt5.order_send.return_value = Mock(retcode=10009, order=12345)
        result = handler.send_order(*args)
        if clearance == "operator":
            assert result is not None and result.order == 12345
            assert not handler.unreconciled_order
            assert mock_mt5.order_send.call_count == 2
        else:
            assert result is None and handler.unreconciled_order
            mock_mt5.order_send.assert_called_once()

    @pytest.mark.parametrize("positions, tick", [(None, Mock(ask=4300., bid=4299.5)), ([], None)])
    @patch('src.core.execution_handler.mt5')
    def test_missing_broker_reads_block_entry(self, mock_mt5, positions, tick):
        mock_mt5.account_info.return_value = Mock(balance=150.)
        mock_mt5.positions_get.return_value = positions
        mock_mt5.symbol_info_tick.return_value = tick
        mock_mt5.ORDER_TYPE_BUY = 0
        assert ExecutionHandler().send_order(0, 4300., 4290., 4310., "TEST", 9999, .01) is None
        mock_mt5.order_send.assert_not_called()


class TestExposureLimits:
    """Tests for position and volume caps."""

    @patch('src.core.execution_handler.mt5')
    def test_blocks_when_max_concurrent_reached(self, mock_mt5):
        """Must refuse new orders when MAX_CONCURRENT_POSITIONS reached."""
        handler = ExecutionHandler()

        # BUG-002 fix: provide real balance — SizingLadder at $200 allows 2 positions
        mock_mt5.account_info.return_value = Mock(balance=200.0)
        mock_mt5.TRADE_RETCODE_DONE = 10009
        mock_mt5.ORDER_TYPE_BUY = 0

        # Mock: 2 positions already open (at the $200-tier limit of 2)
        mock_mt5.positions_get.return_value = [
            Mock(ticket=1, volume=0.01, type=0),
            Mock(ticket=2, volume=0.01, type=0),
        ]

        result = handler.send_order(
            signal=0,
            price=4300.0,
            sl=4290.0,
            tp=4310.0,
            strategy_name="TEST",
            magic=9999,
            lot_size=0.01,
        )

        assert result is None, "Must block when concurrent limit reached"
        mock_mt5.order_send.assert_not_called()

    @patch('src.core.execution_handler.mt5')
    def test_blocks_when_total_volume_exceeded(self, mock_mt5):
        """Must refuse orders that would exceed MAX_TOTAL_VOLUME."""
        handler = ExecutionHandler()

        # Mock: already have 0.03 lots open, trying to add 0.02
        mock_mt5.positions_get.return_value = [
            Mock(ticket=1, volume=0.03, type=0),
        ]
        mock_mt5.account_info.return_value = Mock(balance=200.0)
        mock_mt5.ORDER_TYPE_BUY = 0

        result = handler.send_order(
            signal=0,
            price=4300.0,
            sl=4290.0,
            tp=4310.0,
            strategy_name="TEST",
            magic=9999,
            lot_size=0.02,  # Would exceed 0.04 total
        )

        assert result is None, "Must block when total volume would exceed cap"
        mock_mt5.order_send.assert_not_called()


class TestThresholdScaling:
    """Tests for position sizing at small balances."""

    @patch('src.core.execution_handler.mt5')
    def test_sizing_ladder_at_150_balance(self, mock_mt5):
        """
        SizingLadder: Balance $100-$200 uses 0.01 lots (1 position max).

        Note: The previous test expected 0.02 lots below $200, but that was
        a stale comment from before SizingLadder was introduced. The ladder
        correctly uses 0.01 lots (the broker minimum) at $100-200 for safety.

        SizingLadder rungs:
          $0-$100:    0.01 lots, 1 position  (survival mode)
          $100-$200:  0.01 lots, 1 position  (still 4-9% risk)
          $200-$400:  0.01 lots, 2 positions (growth begins)
          $400-$800:  0.01 lots, 3 positions (scaling)
          $800+:      0.02 lots, 2 positions (full scale)
        """
        handler = ExecutionHandler()

        # Balance at $150: ladder gives 0.01 lots, 1 position max
        mock_mt5.account_info.return_value = Mock(balance=150.0)
        mock_mt5.positions_get.return_value = []
        mock_mt5.symbol_info_tick.return_value = Mock(ask=4300.0, bid=4299.5)
        mock_mt5.order_send.return_value = Mock(retcode=10009, order=12345)
        mock_mt5.TRADE_RETCODE_DONE = 10009
        mock_mt5.ORDER_TYPE_BUY = 0

        result = handler.send_order(
            signal=0,
            price=4300.0,
            sl=4290.0,
            tp=4310.0,
            strategy_name="TEST",
            magic=9999,
            lot_size=0.03,  # Requested size — should be overridden by ladder
        )

        # At $150, SizingLadder gives 0.01 lots
        call_args = mock_mt5.order_send.call_args[0][0]
        assert call_args['volume'] == 0.01, (
            f"At $150 balance, SizingLadder should give 0.01 lots, got {call_args['volume']}"
        )

    @patch('src.core.execution_handler.mt5')
    def test_sizing_ladder_at_900_balance(self, mock_mt5):
        """
        SizingLadder: Balance >= $800 uses 0.02 lots (full scale).
        """
        handler = ExecutionHandler()

        # Balance at $900: ladder gives 0.02 lots, 2 positions max
        mock_mt5.account_info.return_value = Mock(balance=900.0)
        mock_mt5.positions_get.return_value = []
        mock_mt5.symbol_info_tick.return_value = Mock(ask=4300.0, bid=4299.5)
        mock_mt5.order_send.return_value = Mock(retcode=10009, order=12345)
        mock_mt5.TRADE_RETCODE_DONE = 10009
        mock_mt5.ORDER_TYPE_BUY = 0

        result = handler.send_order(
            signal=0,
            price=4300.0,
            sl=4290.0,
            tp=4310.0,
            strategy_name="TEST",
            magic=9999,
            lot_size=0.01,  # Requested size — should be overridden by ladder
        )

        call_args = mock_mt5.order_send.call_args[0][0]
        assert call_args['volume'] == 0.02, (
            f"At $900 balance, SizingLadder should give 0.02 lots, got {call_args['volume']}"
        )


@patch('src.core.execution_handler.mt5')
def test_definitive_broker_rejection_is_not_repeated(mock_mt5):
    mock_mt5.account_info.return_value = Mock(balance=150.)
    mock_mt5.positions_get.return_value = []
    mock_mt5.symbol_info_tick.return_value = Mock(ask=4300., bid=4299.5)
    mock_mt5.ORDER_TYPE_BUY = 0
    mock_mt5.order_send.return_value = Mock(retcode=10019, comment="not enough money")
    assert ExecutionHandler().send_order(0, 4300., 4290., 4310., "TEST", 9999, .01) is None
    assert ops.halt_status() is None
    assert mock_mt5.order_send.call_count == 1


@pytest.mark.parametrize("balance", [float("inf"), float("nan")])
def test_sizing_rejects_nonfinite_account_balance(balance):
    with pytest.raises(ValueError, match="finite"):
        SizingLadder.get_sizing(balance)
    assert not SizingLadder.is_safe_to_trade(balance)


def test_gold_stop_risk_includes_contract_size():
    assert SizingLadder.get_risk_pct(5000., .02, 10.) == .004
    assert SizingLadder.get_risk_pct(5000., .02, 10., contract_size=10.) == .0004


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
