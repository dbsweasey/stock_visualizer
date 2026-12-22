from dataclasses import dataclass, field

@dataclass
class Candle:
    """ Defines a candle for the backend using the typical OHLC model.
    The time should be an bucketed integer for proper handling. 

    Open, high, low, and close prices are handled internally. Calling
    .update() will automatically adjust these fields.

    The constructor requires the following args:
    Args:
        time (int): the open time of the candle
        price (float): initial candle price
        volume (float): shares traded so far. Synthetic candles (no trades) have 0
    """
    time: int
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    indicators: dict = field(default_factory=dict)

    def __init__(self, time, price, volume=0.0):
        self.time = time
        self.open = self.high = self.low = self.close = price
        self.volume = volume
        self.indicators = {}

    def update(self, price, size=0.0):
        """ Updates an existing candle with a new price

        Automatically adjusts high, low, close, and volume.

        Args:
            price (float): New price of the candle
            size (float): Shares traded at that price
        """
        self.high = max(self.high, price)
        self.low = min(self.low, price)
        self.close = price
        self.volume += size

    def merge(self, high, low, close, volume):
        """ Folds a finer candle that comes later in time into this one """
        self.high = max(self.high, high)
        self.low = min(self.low, low)
        self.close = close
        self.volume += volume

    def to_dict(self):
        """ JSON-ready form, sent to the client """
        return dict(self.__dict__)
