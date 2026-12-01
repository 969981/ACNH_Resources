"""ACNH 3.0.3 tool counter reference, static native evidence only.
Caller must establish original eligibility (01AE4D10 and 01AE5024).
"""
from dataclasses import replace
from acnh303_item_record_codec import ItemRecord
USE_MASK=0x03ff0000
PRESERVE_MASK=0xfc00ffff
def require(eligible):
    if eligible is not True:raise ValueError("native tool eligibility required")
def get_count(record,*,eligible=False):
    require(eligible)
    return (record.free_param>>16)&1023
def set_count(record,value,*,eligible=False):
    require(eligible)
    if type(value) is not int or not 0<=value<=1023:raise ValueError("10-bit raw counter required")
    return replace(record,free_param=(record.free_param&PRESERVE_MASK)|(value<<16))
def clear_count(record,*,eligible=False):
    return set_count(record,0,eligible=eligible)
def add_count(record,delta,*,eligible=False):
    c=get_count(record,eligible=eligible)
    if type(delta) is not int or not 0<=delta<=0x7fffffff-1023:raise ValueError("nonnegative bounded delta required")
    return set_count(record,min(c+delta,999),eligible=eligible)
