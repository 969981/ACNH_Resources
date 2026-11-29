using System.Buffers.Binary;
namespace Acnh.ItemCodec;
public readonly record struct ItemRecord(ushort ItemId, byte Flag2, byte Flag3, uint FreeParam)
{
    public static ItemRecord Decode(ReadOnlySpan<byte> data)
    {
        if(data.Length!=8) throw new ArgumentException("record length");
        return new(BinaryPrimitives.ReadUInt16LittleEndian(data),data[2],data[3],BinaryPrimitives.ReadUInt32LittleEndian(data[4..]));
    }
    public byte[] Encode()
    {
        var b=new byte[8]; BinaryPrimitives.WriteUInt16LittleEndian(b,ItemId);
        b[2]=Flag2; b[3]=Flag3; BinaryPrimitives.WriteUInt32LittleEndian(b.AsSpan(4),FreeParam); return b;
    }
    public int OrdinaryQuantity(int limit,bool instanceEligible=false)
    {
        if(!instanceEligible || ItemId==0xfffe || limit is not (3 or 5 or 10 or 30 or 50 or 99))
            throw new ArgumentException("ordinary eligibility");
        int q=(int)(FreeParam&255)+1;
        if(q>limit) throw new ArgumentException("encoded quantity");
        return q;
    }
    public ItemRecord WithOrdinaryQuantity(int quantity,int limit,bool instanceEligible=false)
    {
        OrdinaryQuantity(limit,instanceEligible);
        if(quantity<1 || quantity>limit) throw new ArgumentException("quantity");
        return this with {FreeParam=(FreeParam&0xffffff00u)|(uint)(quantity-1)};
    }
}
public sealed class DenominationIndex
{
    private readonly Dictionary<(string,int),ushort> rows=new();
    public DenominationIndex(IEnumerable<(string Unit,int Amount,ushort ItemId)> entries)
    {
        foreach(var (u,a,id) in entries)
            if(u is not ("bell" or "turnip") || a<=0 || !rows.TryAdd((u,a),id))
                throw new ArgumentException("invalid denomination");
    }
    public ushort Lookup(string unit,int amount) => rows.TryGetValue((unit,amount),out var id)
        ? id : throw new ArgumentException("unknown exact denomination");
}
