using System.Text.Json;
using Acnh.ItemCodec;
using var doc=JsonDocument.Parse(File.ReadAllText(args[0]));
var root=doc.RootElement;
int count=0;
void Check(bool ok){if(!ok)throw new Exception("vector mismatch");count++;}
string Hex(byte[] b)=>Convert.ToHexString(b).ToLowerInvariant();
foreach(var v in root.GetProperty("records").EnumerateArray())
    Check(Hex(ItemRecord.Decode(Convert.FromHexString(v.GetProperty("hex").GetString()!)).Encode())==v.GetProperty("roundtrip").GetString());
foreach(var v in root.GetProperty("quantities").EnumerateArray())
{
    string? actual=null;
    try{actual=Hex(ItemRecord.Decode(Convert.FromHexString(v.GetProperty("hex").GetString()!))
        .WithOrdinaryQuantity(v.GetProperty("quantity").GetInt32(),v.GetProperty("limit").GetInt32(),v.GetProperty("eligible").GetBoolean()).Encode());}
    catch(ArgumentException){}
    Check(actual==v.GetProperty("expected").GetString());
}
var index=new DenominationIndex(root.GetProperty("denominations").EnumerateArray().Select(v=>
    (v.GetProperty("unit").GetString()!,v.GetProperty("amount").GetInt32(),v.GetProperty("item_id").GetUInt16())));
foreach(var v in root.GetProperty("queries").EnumerateArray())
{
    int? actual=null;
    try{actual=index.Lookup(v.GetProperty("unit").GetString()!,v.GetProperty("amount").GetInt32());}
    catch(ArgumentException){}
    Check(actual==(v.GetProperty("item_id").ValueKind==JsonValueKind.Null?null:v.GetProperty("item_id").GetInt32()));
}
Console.WriteLine($"C# vectors passed: {count}");

if(args.Length>1){
    using var rv=JsonDocument.Parse(File.ReadAllText(args[1]));
    int passed=0;
    foreach(var v in rv.RootElement.EnumerateArray()){
        int? actual=null;
        try{actual=RemakeCodec.Encode(v.GetProperty("word").GetUInt16(),v.GetProperty("mode").GetInt32(),v.GetProperty("value").GetInt32(),v.GetProperty("count").GetInt32(),v.GetProperty("cap").GetInt32(),v.GetProperty("eligible").GetBoolean(),v.GetProperty("special").GetBoolean());}
        catch(ArgumentException){}
        if(actual!=(v.GetProperty("expected").ValueKind==JsonValueKind.Null?null:v.GetProperty("expected").GetInt32()))throw new Exception("remake vector mismatch");
        passed++;
    }
    Console.WriteLine($"C# remake vectors passed: {passed}");
}
