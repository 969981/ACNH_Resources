"""ACNH 3.0.3 offline typed record facade. Static catalog is not a runtime gate."""
from dataclasses import replace
from acnh303_item_record_codec import ItemRecord, EMPTY_ID, STACK_LIMITS
from acnh303_tool_counter_codec import get_count,set_count,clear_count,add_count
from acnh303_remake_codec import decode as decode_remake,encode as encode_remake
from acnh303_flower_instance_codec import FlowerRecord,decode_genes,encode_genes

class ItemInstanceCore:
    def __init__(self,db):
        self.db=db
    def profile(self,item_id):
        row=self.db.execute("SELECT quantity_model,stack_limit,counter_eligible,effective_limit,remake_count_a,remake_count_b,remake_ability,native_parameter_type FROM instance_catalog WHERE item_id=?",(item_id,)).fetchone()
        if row is None or item_id==EMPTY_ID:raise ValueError("unknown or empty inventory item")
        return row
    def inventory(self,raw):
        return ItemRecord.decode(raw)
    def quantity(self,r,*,gate=False):
        p=self.profile(r.item_id)
        if p[0]!="ordinary_count_low_byte_conditional" or p[1] not in STACK_LIMITS:raise ValueError("not a supported stack candidate")
        return r.ordinary_quantity(p[1],instance_eligible=gate)
    def with_quantity(self,r,value,*,gate=False):
        self.quantity(r,gate=gate)
        return r.with_ordinary_quantity(value,self.profile(r.item_id)[1],instance_eligible=gate)
    def counter(self,r,*,gate=False):
        p=self.profile(r.item_id)
        if p[2]!=1:raise ValueError("not a static counter candidate")
        return get_count(r,eligible=gate)
    def with_counter(self,r,value,*,gate=False):
        self.counter(r,gate=gate)
        return set_count(r,value,eligible=gate)
    def add_counter(self,r,delta,*,gate=False):
        self.counter(r,gate=gate)
        return add_count(r,delta,eligible=gate)
    def remaining(self,r,*,gate=False):
        p=self.profile(r.item_id)
        c=self.counter(r,gate=gate)
        if p[3] is None or p[3]<=0:raise ValueError("no positive effective limit")
        return p[3]-c
    def remake(self,r,*,gate=False):
        p=self.profile(r.item_id)
        if gate is not True or p[5] is None or p[5]<1 or p[7] not in ("Ftr","Tool","Smartphone","SettingLadder"):
            raise ValueError("conditional remake gate required")
        return decode_remake(r.free_param&65535)
    def with_remake(self,r,mode,value,*,gate=False,special=False):
        self.remake(r,gate=gate);p=self.profile(r.item_id)
        v=encode_remake(r.free_param&65535,mode,value,p[5],p[6],eligible=True,special=special)
        return replace(r,free_param=(r.free_param&0xffff0000)|v)
    def denomination(self,unit,amount):
        if type(amount) is not int or amount<=0 or unit not in ("bell","turnip"):raise ValueError("invalid denomination")
        row=self.db.execute("SELECT item_id FROM instance_catalog WHERE nominal_unit=? AND nominal_amount=?",(unit,amount)).fetchone()
        if row is None:raise ValueError("unknown denomination")
        return row[0]
    def flower(self,raw,*,field_gate=False):
        if field_gate is not True:raise ValueError("field flower context required")
        r=FlowerRecord.unpack(raw)
        if self.db.execute("SELECT 1 FROM flower_stage WHERE plant_id=?",(r.item_id,)).fetchone() is None:
            raise ValueError("unknown field flower ID")
        return r
    def with_flower_genes(self,raw,genes,*,field_gate=False):
        r=self.flower(raw,field_gate=field_gate)
        return r.with_gene_byte(encode_genes(genes)).pack()
