"""
Snowflake ID Generator for Tellerra.
64-bit thread-safe distributed unique ID generator.

Bit Distribution:
- 1 bit: Sign (always 0 for positive)
- 41 bits: Timestamp (milliseconds since custom epoch)
- 10 bits: Machine/Worker ID (0-1023)
- 12 bits: Sequence (0-4095 per millisecond)
"""
import threading
import time

# Custom Epoch: 2026-01-01 00:00:00 UTC
TELLERRA_EPOCH = 1767225600000  # milliseconds

# Bit lengths
TIMESTAMP_BITS = 41
MACHINE_ID_BITS = 10
SEQUENCE_BITS = 12

# Maximum values
MAX_MACHINE_ID = (1 << MACHINE_ID_BITS) - 1  # 1023
MAX_SEQUENCE = (1 << SEQUENCE_BITS) - 1  # 4095

# Bit shifts
MACHINE_ID_SHIFT = SEQUENCE_BITS
TIMESTAMP_SHIFT = SEQUENCE_BITS + MACHINE_ID_BITS


class SnowflakeGenerator:
    """
    Thread-safe Snowflake ID generator.
    
    Generates unique 64-bit integers suitable for primary keys.
    IDs are sortable by time (roughly chronological order).
    """
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls, machine_id: int = 1):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self, machine_id: int = 1):
        if self._initialized:
            return
        
        if not 0 <= machine_id <= MAX_MACHINE_ID:
            raise ValueError(f"Machine ID must be between 0 and {MAX_MACHINE_ID}")
        
        self.machine_id = machine_id
        self._lock = threading.Lock()
        self._last_timestamp = -1
        self._sequence = 0
        self._initialized = True
    
    def _current_timestamp(self) -> int:
        """Get current timestamp in milliseconds since TELLERRA_EPOCH."""
        return int(time.time() * 1000) - TELLERRA_EPOCH
    
    def _wait_next_millis(self, last_timestamp: int) -> int:
        """Wait until next millisecond."""
        timestamp = self._current_timestamp()
        while timestamp <= last_timestamp:
            timestamp = self._current_timestamp()
        return timestamp
    
    def generate(self) -> int:
        """
        Generate a new Snowflake ID.
        
        Returns:
            int: 64-bit unique identifier
        """
        with self._lock:
            timestamp = self._current_timestamp()
            
            if timestamp < self._last_timestamp:
                # Clock moved backwards, wait until we catch up
                timestamp = self._wait_next_millis(self._last_timestamp)
            
            if timestamp == self._last_timestamp:
                # Same millisecond, increment sequence
                self._sequence = (self._sequence + 1) & MAX_SEQUENCE
                if self._sequence == 0:
                    # Sequence overflow, wait for next millisecond
                    timestamp = self._wait_next_millis(self._last_timestamp)
            else:
                # New millisecond, reset sequence
                self._sequence = 0
            
            self._last_timestamp = timestamp
            
            # Compose the ID
            # 1 bit sign (0) + 41 bits timestamp + 10 bits machine + 12 bits sequence
            return (
                (timestamp << TIMESTAMP_SHIFT) |
                (self.machine_id << MACHINE_ID_SHIFT) |
                self._sequence
            )


# Singleton instance for default use
_snowflake = SnowflakeGenerator(machine_id=1)


def generate_snowflake_id() -> int:
    """
    Generate a Snowflake ID using the default generator.
    
    Returns:
        int: 64-bit unique identifier suitable for Django primary keys
    """
    return _snowflake.generate()


def decode_snowflake_id(snowflake_id: int) -> dict:
    """
    Decode a Snowflake ID to extract its components.
    
    Args:
        snowflake_id: The 64-bit ID to decode
        
    Returns:
        dict: Contains timestamp_ms, machine_id, sequence, and datetime
    """
    timestamp_ms = (snowflake_id >> TIMESTAMP_SHIFT) + TELLERRA_EPOCH
    machine_id = (snowflake_id >> MACHINE_ID_SHIFT) & MAX_MACHINE_ID
    sequence = snowflake_id & MAX_SEQUENCE
    
    return {
        'timestamp_ms': timestamp_ms,
        'machine_id': machine_id,
        'sequence': sequence,
        'datetime_utc': time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(timestamp_ms / 1000))
    }
