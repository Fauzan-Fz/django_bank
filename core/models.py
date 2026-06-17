"""
Core models for Tellerra.
"""
from django.db import models

from .utils import generate_snowflake_id


class SnowflakeBaseModel(models.Model):
    """
    Abstract base model that uses Snowflake IDs as primary keys.
    
    All Tellerra models should inherit from this to ensure consistent,
    distributed-safe ID generation suitable for banking systems.
    
    The Snowflake ID provides:
    - Roughly chronological ordering (sortable by time)
    - No central coordination required (distributed-safe)
    - 64-bit integers (efficient storage and indexing)
    - High throughput (4096 IDs per millisecond per worker)
    """
    id = models.BigIntegerField(
        primary_key=True,
        editable=False,
        default=generate_snowflake_id,
        help_text="Snowflake ID: 64-bit distributed unique identifier"
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        abstract = True
        ordering = ['-created_at']
        
    def __str__(self) -> str:
        return f"{self.__class__.__name__}(id={self.id})"
    
    @property
    def snowflake_info(self) -> dict:
        """Decode and return Snowflake ID metadata."""
        from .utils import decode_snowflake_id
        return decode_snowflake_id(self.id)
