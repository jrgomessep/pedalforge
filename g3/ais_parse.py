import struct,sys,collections
d=open(sys.argv[1],'rb').read()
u=lambda o:struct.unpack_from('<I',d,o)[0]
# AIS opcodes (FROM MEMORY, TI SPRAB04 / AISgen)
names={0x58535901:'SectionLoad',0x58535902:'RequestCRC',0x58535903:'EnableCRC',0x58535904:'DisableCRC',
 0x58535905:'Jump',0x58535906:'JumpClose',0x58535907:'Set',0x58535908:'StartOver',0x5853590A:'SectionFill',
 0x5853590B:'Ping',0x5853590D:'FunctionExecute',0x58535963:'SeqReadEnable'}
print('magic %#010x'%u(0)); p=4; cnt=collections.Counter()
while p<len(d):
    op=u(p); n=names.get(op,'??'); cnt[n]+=1
    if n=='SectionLoad':
        a,s=u(p+4),u(p+8); p+=12+((s+3)&~3)
    elif n=='FunctionExecute':
        w=u(p+4); idx,na=w&0xffff,w>>16; args=[u(p+8+4*i) for i in range(na)]
        print(f'{p:#06x} FunctionExecute idx={idx} nargs={na} args=',[hex(x) for x in args]); p+=8+4*na
    elif n=='Set':
        t,a,v,sl=[u(p+4+4*i) for i in range(4)]
        print(f'{p:#06x} Set type={t:#x} addr={a:#010x} data={v:#x} sleep={sl}'); p+=20
    elif n=='JumpClose':
        print(f'{p:#06x} JumpClose entry={u(p+4):#010x}'); p+=8
    elif n=='SeqReadEnable':
        print(f'{p:#06x} SeqReadEnable'); p+=4
    else:
        print(f'{p:#06x} opcode desconhecido {op:#010x}'); break
print('fim em',hex(p),'de',hex(len(d)),'| contagem:',dict(cnt))
