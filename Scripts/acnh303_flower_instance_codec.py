"""Offline ACNH 3.0.3 flower record codec. Unknown bits are preserved.
No live memory access; semantics beyond the proven local operations are not implied.
"""
from dataclasses import dataclass,replace
import struct
from fractions import Fraction
GENE=0xff
COUNTER=0x1f00
SLOTS=0x7fe000
STATUS=0x800000
GOLD=0x1000000
UNKNOWN=0xfe000000
BLACK_ROSES=frozenset((60278,60279,60280))
GOLD_ROSES=frozenset((60284,60285,60286))
def checked(v,maxval):
    if not isinstance(v,int) or not 0<=v<=maxval:raise ValueError(v)
    return v
def decode_genes(byte):
    checked(byte,255)
    return tuple((0,1,1,2)[byte>>(2*i)&3] for i in range(4))
def encode_genes(values):
    values=tuple(values)
    if len(values)!=4:raise ValueError("four loci required")
    return sum((0,1,3)[checked(v,2)]<<(i*2) for i,v in enumerate(values))
@dataclass(frozen=True)
class FlowerRecord:
    item_id:int
    flag2:int
    flag3:int
    free_param:int
    def __post_init__(self):
        for v,m in zip((self.item_id,self.flag2,self.flag3,self.free_param),(65535,255,255,0xffffffff)):checked(v,m)
    @classmethod
    def unpack(cls,b):
        if len(b)!=8:raise ValueError("exactly 8 bytes required")
        return cls(*struct.unpack("<HBBI",b))
    def pack(self):return struct.pack("<HBBI",self.item_id,self.flag2,self.flag3,self.free_param)
    @property
    def gene_byte(self):return self.free_param&255
    @property
    def counter(self):return self.free_param>>8&31
    @property
    def slots(self):return self.free_param>>13&1023
    @property
    def status(self):return bool(self.free_param&STATUS)
    @property
    def gold(self):return bool(self.free_param&GOLD)
    @property
    def unknown(self):return self.free_param&UNKNOWN
    def _with(self,mask,value):return replace(self,free_param=(self.free_param&~mask)|(value&mask))
    def with_gene_byte(self,v):return self._with(GENE,checked(v,255))
    def increment_counter(self):return self._with(COUNTER,(self.counter+1 if self.counter<20 else self.counter)<<8)
    def set_slot(self,slot):return self._with(SLOTS,(self.slots|1<<checked(slot,9))<<13)
    def with_coordinate_status(self,state):return self._with(STATUS,STATUS if state else 0)
    def grant_gold(self):return self._with(GOLD,GOLD) if self.item_id in BLACK_ROSES else self
    def consume_gold_on_success(self):return self._with(GOLD,0) if self.item_id in BLACK_ROSES else self
    def clear_score_state(self):return self._with(COUNTER|SLOTS,0)
    def raw_score(self,regulation_increment=0):
        checked(regulation_increment,1)
        c=self.counter+regulation_increment;n=self.slots.bit_count()
        return (5 if c<4 else c*5-10)+(75 if n>=5 else 20 if n==1 else n*15)
def score_gate_probability(score):
    checked(score,225)
    return Fraction((min(score,100)*(1<<32)+99)//100,1<<32)
def coordinate_index(x,y):
    # Native coordinates divide by 2 with truncation toward zero; -1 is accepted.
    if not (-1<=x<288 and -1<=y<256):return None
    x=(x+(x<0))//2;y=(y+(y<0))//2
    return ((x+y*144)>>3,x&7)
def bitmap_get(b,x,y):
    if len(b)!=2304:raise ValueError("expected 2304 bytes")
    idx=coordinate_index(x,y)
    return bool(b[idx[0]]&(1<<idx[1])) if idx is not None else False
def bitmap_update(b,x,y,state):
    if len(b)!=2304:raise ValueError("expected 2304 bytes")
    idx=coordinate_index(x,y)
    if idx is None:return bytes(b),False
    a=bytearray(b);i,j=idx;before=bool(a[i]&(1<<j))
    a[i]=(a[i]&~(1<<j))|(bool(state)<<j)
    # Native set returns already-set; clear returns already-clear, not success.
    return bytes(a),before==bool(state)
def lookup_gene(db,native_index,byte):
    checked(byte,255)
    row=db.execute("SELECT original_row,primary_id,secondary_id,preferred_id_before_stage FROM gene_lookup WHERE native_index=? AND gene_byte=?",(native_index,byte)).fetchone()
    if row is None:raise ValueError("unsupported species")
    return tuple(row)
