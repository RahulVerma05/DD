import asyncio, copy, json, os, random, secrets, string, time
from aiohttp import web, WSMsgType

ROOT = os.path.dirname(os.path.abspath(__file__))
MAX_PLAYERS, MAX_ROUNDS = 4, 25
COLORS = {'sand':'#b78464','sky':'#80bfd0','pink':'#d787ae','orange':'#e99a4f','red':'#df705c','yellow':'#e4c35d','green':'#71ae80','blue':'#708dc7'}
def city(name, price, group, rents, build):
    return {'type':'city','name':name,'price':price*10,'group':group,'rents':[x*10 for x in rents],'build':build*10,'houses':0,'mortgaged':False,'owner':None}
def station(name): return {'type':'station','name':name,'price':2000,'mortgaged':False,'owner':None}
def utility(name): return {'type':'utility','name':name,'price':1500,'mortgaged':False,'owner':None}
def space(typ,name,icon,desc=''): return {'type':typ,'name':name,'icon':icon,'desc':desc}
BOARD = [
 space('go','Shubh Aarambh','🏁','Collect ₹1,000'),city('Jaipur',60,'sand',[2,10,30,90,160,250],50),space('community','Community','📦'),city('Jodhpur',60,'sand',[4,20,60,180,320,450],50),space('tax','Income Tax','🧾','₹2,000'),station('Delhi Station'),city('Agra',100,'sky',[6,30,90,270,400,550],50),space('chance','Kismat','✨'),city('Lucknow',100,'sky',[6,30,90,270,400,550],50),city('Varanasi',120,'sky',[8,40,100,300,450,600],50),
 space('jail','Jail / Visiting','🚦'),city('Amritsar',140,'pink',[10,50,150,450,625,750],100),utility('Bijli Board'),city('Chandigarh',140,'pink',[10,50,150,450,625,750],100),city('Shimla',160,'pink',[12,60,180,500,700,900],100),station('Mumbai Station'),city('Ahmedabad',180,'orange',[14,70,200,550,750,950],100),space('community','Community','📦'),city('Surat',180,'orange',[14,70,200,550,750,950],100),city('Udaipur',200,'orange',[16,80,220,600,800,1000],100),
 space('rest','Free Parking','🛺'),city('Kolkata',220,'red',[18,90,250,700,875,1050],150),space('chance','Kismat','✨'),city('Guwahati',220,'red',[18,90,250,700,875,1050],150),city('Shillong',240,'red',[20,100,300,750,925,1100],150),station('Chennai Station'),city('Bhubaneswar',260,'yellow',[22,110,330,800,975,1150],150),city('Hyderabad',260,'yellow',[22,110,330,800,975,1150],150),utility('Jal Board'),city('Pune',280,'yellow',[24,120,360,850,1025,1200],150),
 space('gotojail','Go to Jail','👮'),city('Bengaluru',300,'green',[26,130,390,900,1100,1275],200),city('Chennai',300,'green',[26,130,390,900,1100,1275],200),space('community','Community','📦'),city('Kochi',320,'green',[28,150,450,1000,1200,1400],200),station('Kolkata Station'),space('chance','Kismat','✨'),city('Goa',350,'blue',[35,175,500,1100,1300,1500],200),space('tax','Luxury Tax','💎','₹1,000'),city('Mumbai',400,'blue',[50,200,600,1400,1700,2000],200)]
rooms = {}

def code_new():
    while True:
        code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(6))
        if code not in rooms: return code

def clean_name(value):
    if not isinstance(value,str): raise ValueError('Enter a player name.')
    value=' '.join(value.split())
    if not 1<=len(value)<=18 or any(ord(c)<32 for c in value): raise ValueError('Name must be 1–18 characters.')
    return value

def log(r, text): r['log'].insert(0,text); del r['log'][35:]
def group(r,g): return [t for t in r['board'] if t.get('group')==g]
def held(r,p): return [t for t in r['board'] if t.get('owner')==p]
def complete(r,p,g): return all(t['owner']==p for t in group(r,g))
def player(r,p): return next(x for x in r['players'] if x['id']==p)
def active(r): return [p for p in r['players'] if p['active']]
def worth(r,p):
    if not p['active']: return 0
    return p['cash']+sum((t['price']//2 if t['mortgaged'] else t['price']) + t.get('houses',0)*t.get('build',0)//2 for t in held(r,p['id']))
def supply(r): return (sum(t.get('houses',0) for t in r['board'] if 0<t.get('houses',0)<5),sum(1 for t in r['board'] if t.get('houses')==5))
def notice(r,msg): r['notice']=msg; log(r,msg)

def bankrupt(r,p,creditor=None):
    p['active']=False; p['cash']=0; p['jail']=False
    for t in held(r,p['id']):
        if creditor: t['owner']=creditor['id']
        else: t.update(owner=None,mortgaged=False); t['houses']=0 if t['type']=='city' else t.get('houses',0)
    log(r, f"{p['name']} is bankrupt." + (f" Their deeds went to {creditor['name']}." if creditor else ' Their deeds returned to the bank.'))

def pay(r,p,amount,creditor=None):
    # Mandatory automatic liquidation avoids blocking an interactive game on a debt.
    while p['cash']<amount:
        buildings=[t for t in held(r,p['id']) if t.get('type')=='city' and t['houses'] and t['houses']==max(x['houses'] for x in group(r,t['group']))]
        if buildings:
            t=max(buildings,key=lambda x:x['build']); houses,_=supply(r)
            if t['houses']==5 and houses+4>32:
                # Liquidate the whole group when there aren't four bank houses to break a hotel.
                gs=group(r,t['group'])
                for x in gs: p['cash']+=x['houses']*x['build']//2; x['houses']=0
                log(r,f"{p['name']} sold the buildings in a colour group.")
            else:
                t['houses']-=1; p['cash']+=t['build']//2; log(r,f"{p['name']} sold a building on {t['name']}.")
            continue
        deeds=[t for t in held(r,p['id']) if not t['mortgaged'] and (t['type']!='city' or not any(x['houses'] for x in group(r,t['group'])))]
        if not deeds: break
        t=max(deeds,key=lambda x:x['price']); t['mortgaged']=True; p['cash']+=t['price']//2; log(r,f"{p['name']} mortgaged {t['name']} to raise cash.")
    paid=min(p['cash'],amount); p['cash']-=paid
    if creditor: creditor['cash']+=paid
    if paid<amount: bankrupt(r,p,creditor); return False
    return True

def rent(r,t,total):
    if t['mortgaged']: return 0
    own=t['owner']
    if t['type']=='city': return t['rents'][t['houses']]*(4 if t['houses']==0 and complete(r,own,t['group']) else 2 if t['houses']==0 else 1)
    if t['type']=='station': return [0,500,1000,2000,4000][sum(x['type']=='station' for x in held(r,own))]
    return total*(10 if sum(x['type']=='utility' for x in held(r,own))==2 else 4)*10

def end_game(r,reason):
    living=active(r); scores=sorted([{'name':p['name'],'worth':worth(r,p)} for p in r['players']],key=lambda x:-x['worth']); r['scores']=scores
    if len(living)==1: message=f"{living[0]['name']} wins as the last player standing!"
    else:
        best=scores[0]['worth'] if scores else 0; names=[x['name'] for x in scores if x['worth']==best and any(p['name']==x['name'] and p['active'] for p in r['players'])]; message=f"{' and '.join(names)} {'tie' if len(names)>1 else 'wins'} with ₹{best:,} in net worth!"
    r['phase']='ended'; r['auction']=None; notice(r,reason+' '+message)

def next_turn(r):
    if len(active(r))<=1: end_game(r,'Game over.'); return
    old=r['turn']; n=len(r['players']); j=(old+1)%n
    while not r['players'][j]['active']: j=(j+1)%n
    if j<=old:
        r['round']+=1
        if r['round']>MAX_ROUNDS: r['round']=MAX_ROUNDS; end_game(r,'25 rounds completed.'); return
    r['turn']=j; r['doubles']=0; r['phase']='jail' if r['players'][j]['jail'] else 'roll'; notice(r,f"{r['players'][j]['name']}'s turn.")

def after_landing(r):
    if len(active(r))<=1: end_game(r,'Game over.'); return
    p=r['players'][r['turn']]
    if not p['active'] or p['jail'] or not r['doubles']: next_turn(r)
    else: r['phase']='roll'; notice(r,f"{p['name']} rolled doubles and gets another roll.")

def jail(r,p): p['pos']=10; p['jail']=True; p['jail_turns']=0; r['doubles']=0; log(r,f"{p['name']} goes to jail."); next_turn(r)
def move(r,p,n):
    old=p['pos']; p['pos']=(old+n)%40
    if n>0 and old+n>=40: p['cash']+=1000; log(r,f"{p['name']} passed Shubh Aarambh and collected ₹1,000.")

def land(r,p,total,depth=0):
    if depth>3: after_landing(r); return
    t=r['board'][p['pos']]; log(r,f"{p['name']} landed on {t['name']}.")
    if t['type'] in ('city','station','utility'):
        if t['owner'] is None:
            r['phase']='buy'; notice(r,f"{p['name']} may buy {t['name']} for ₹{t['price']:,} or send it to auction."); return
        if t['owner']!=p['id'] and not t['mortgaged']:
            owner=player(r,t['owner']); amount=rent(r,t,total); log(r,f"{p['name']} owes {owner['name']} ₹{amount:,} in rent."); pay(r,p,amount,owner)
    elif t['type']=='tax':
        amount=2000 if p['pos']==4 else 1000; log(r,f"{p['name']} pays ₹{amount:,} in tax."); pay(r,p,amount)
    elif t['type']=='gotojail': jail(r,p); return
    elif t['type'] in ('chance','community'):
        # Short shared surprise deck for the multiplayer prototype.
        typ,amount,text=random.choice([('cash',1200,'Festival bonus'),('cash',500,'Bank dividend'),('cash',-500,'Medical bill'),('cash',-750,'Unexpected repairs'),('go',0,'Advance to Shubh Aarambh'),('jail',0,'Go directly to jail'),('back',3,'Go back three spaces')])
        log(r,f"{t['name']}: {text}.")
        if typ=='cash':
            if amount>0: p['cash']+=amount; log(r,f"{p['name']} receives ₹{amount:,}.")
            else: pay(r,p,-amount); log(r,f"{p['name']} pays ₹{-amount:,}.")
        elif typ=='jail': jail(r,p); return
        elif typ=='go': move(r,p,(40-p['pos'])%40 or 40); land(r,p,total,depth+1); return
        elif typ=='back': move(r,p,-3); land(r,p,total,depth+1); return
    after_landing(r)

def begin(r):
    if len(r['players'])<2: raise ValueError('At least two players are needed.')
    r.update(status='playing',board=copy.deepcopy(BOARD),phase='roll',turn=0,round=1,doubles=0,dice=[1,1],roll_id=0,auction=None,scores=[])
    for p in r['players']: p.update(cash=10000,pos=0,active=True,jail=False,jail_turns=0)
    notice(r,f"Game on! {r['players'][0]['name']} rolls first.")

def auction_next(r):
    a=r['auction']; remaining=[p['id'] for p in active(r) if p['id'] not in a['passed']]
    if not remaining or (len(remaining)==1 and a['highest'] is not None):
        t=r['board'][a['tile']]
        if a['highest'] is not None:
            p=player(r,a['highest']); p['cash']-=a['bid']; t['owner']=p['id']; log(r,f"{p['name']} won {t['name']} for ₹{a['bid']:,}.")
        else: log(r,f"No bids for {t['name']}; it remains with the bank.")
        r['auction']=None; after_landing(r); return
    ids=[p['id'] for p in r['players']]; start=ids.index(a['actor'])
    for offset in range(1,len(ids)+1):
        target=ids[(start+offset)%len(ids)]
        if target in remaining and target!=a['highest']: a['actor']=target; break
    notice(r,f"Auction: {player(r,a['actor'])['name']} may bid or pass.")

def manage(r,p,op,index):
    if r['phase'] not in ('roll','jail') or r['players'][r['turn']]['id']!=p['id']: raise ValueError('Manage properties at the start of your turn.')
    if not isinstance(index,int) or isinstance(index,bool) or not 0<=index<len(r['board']): raise ValueError('Select a property.')
    t=r['board'][index]
    if t.get('owner')!=p['id']: raise ValueError('You do not own that property.')
    if op=='mortgage':
        if t['mortgaged']:
            cost=t['price']//2+(t['price']//2+9)//10
            if p['cash']<cost: raise ValueError('Not enough cash to repay the mortgage plus interest.')
            p['cash']-=cost; t['mortgaged']=False; notice(r,f"{p['name']} repaid the mortgage on {t['name']}.")
        else:
            if t['type']=='city' and any(x['houses'] for x in group(r,t['group'])): raise ValueError('Sell all buildings in this colour group first.')
            t['mortgaged']=True; p['cash']+=t['price']//2; notice(r,f"{p['name']} mortgaged {t['name']}.")
    elif op=='build':
        if t['type']!='city' or not complete(r,p['id'],t['group']): raise ValueError('Own the full colour group before building.')
        gs=group(r,t['group']); h=t['houses']; houses,hotels=supply(r)
        if any(x['mortgaged'] for x in gs) or h!=min(x['houses'] for x in gs) or h>=5: raise ValueError('Build evenly; no deed in the group can be mortgaged.')
        if (h==4 and hotels>=12) or (h<4 and houses>=32): raise ValueError('No buildings left in the bank.')
        if p['cash']<t['build']: raise ValueError('Not enough cash.')
        p['cash']-=t['build']; t['houses']+=1; notice(r,f"{p['name']} built {'a hotel' if t['houses']==5 else 'a house'} on {t['name']}.")
    elif op=='sell':
        if t['type']!='city' or not t['houses'] or t['houses']!=max(x['houses'] for x in group(r,t['group'])): raise ValueError('Sell buildings evenly in the group.')
        if t['houses']==5 and supply(r)[0]+4>32: raise ValueError('The bank needs four houses available to break a hotel.')
        t['houses']-=1; p['cash']+=t['build']//2; notice(r,f"{p['name']} sold a building on {t['name']}.")


def perform(r,p,data):
    kind=data.get('type')
    if kind=='leave':
        if r['status']=='lobby':
            r['players'].remove(p)
            if r['host']==p['id']: r['host']=r['players'][0]['id'] if r['players'] else None
            log(r,f"{p['name']} left the room.")
        elif p['active'] and r['phase']!='ended':
            was_turn=r['players'][r['turn']]['id']==p['id']; bankrupt(r,p)
            if r['auction'] and p['id'] not in r['auction']['passed']: r['auction']['passed'].append(p['id']); r['auction']['highest']=None if r['auction']['highest']==p['id'] else r['auction']['highest']
            if len(active(r))<=1: end_game(r,'Game over.')
            elif r['auction']: auction_next(r)
            elif was_turn: next_turn(r)
        return
    if kind=='remove_offline':
        if r['host']!=p['id']: raise ValueError('Only the host can remove a disconnected player.')
        target=next((x for x in r['players'] if x['id']==data.get('player_id')),None)
        if not target or target['connected'] or target['id']==p['id']: raise ValueError('Only a disconnected player can be removed.')
        perform(r,target,{'type':'leave'}); log(r,f"{p['name']} removed disconnected player {target['name']}."); return
    if kind=='start':
        if r['status']!='lobby' or r['host']!=p['id']: raise ValueError('Only the host can start the game.')
        if any(not x['connected'] for x in r['players']): raise ValueError('All players must be connected before starting.')
        begin(r); return
    if r['status']!='playing' or r['phase']=='ended' or not p['active']: raise ValueError('This action is not available.')
    if kind in ('build','sell','mortgage'): manage(r,p,kind,data.get('tile')); return
    if r['phase']=='auction':
        a=r['auction']
        if p['id']!=a['actor']: raise ValueError('Wait for your auction turn.')
        if kind=='pass_bid': a['passed'].append(p['id']); log(r,f"{p['name']} passed in the auction.")
        elif kind=='bid':
            bid=data.get('amount')
            if not isinstance(bid,int) or isinstance(bid,bool) or bid<a['bid']+100 or bid>p['cash']: raise ValueError('Bid must be at least ₹100 above the current bid and within your cash.')
            a['bid']=bid; a['highest']=p['id']; log(r,f"{p['name']} bid ₹{bid:,}.")
        else: raise ValueError('Bid or pass in the auction.')
        auction_next(r); return
    if r['players'][r['turn']]['id']!=p['id']: raise ValueError('It is not your turn.')
    if r['phase']=='buy':
        t=r['board'][p['pos']]
        if kind=='buy':
            if p['cash']<t['price']: raise ValueError('Not enough cash; auction the property instead.')
            p['cash']-=t['price']; t['owner']=p['id']; log(r,f"{p['name']} bought {t['name']} for ₹{t['price']:,}."); after_landing(r); return
        if kind=='auction':
            r['phase']='auction'; r['auction']={'tile':p['pos'],'bid':0,'highest':None,'passed':[],'actor':p['id']}; notice(r,f"{t['name']} is up for auction. {p['name']} bids first."); return
        raise ValueError('Buy the property or send it to auction.')
    if r['phase']=='jail' and kind=='pay_jail':
        if not pay(r,p,500): next_turn(r); return
        p['jail']=False; r['phase']='roll'; notice(r,f"{p['name']} paid ₹500 to leave jail. Roll to move."); return
    if kind!='roll' or r['phase'] not in ('roll','jail'): raise ValueError('This action is not available now.')
    a=secrets.randbelow(6)+1; b=secrets.randbelow(6)+1; r['dice']=[a,b]; r['roll_id']+=1; log(r,f"{p['name']} rolled {a} + {b}.")
    if r['phase']=='jail':
        if a==b: p['jail']=False; r['doubles']=0; log(r,f"{p['name']} rolled doubles and left jail.")
        else:
            p['jail_turns']+=1
            if p['jail_turns']<3: notice(r,f"{p['name']} did not roll doubles and stays in jail."); next_turn(r); return
            if not pay(r,p,500): next_turn(r); return
            p['jail']=False; log(r,f"{p['name']} paid ₹500 after the third attempt.")
    else:
        r['doubles']=r['doubles']+1 if a==b else 0
        if r['doubles']>=3: log(r,'Three doubles in a row!'); jail(r,p); return
    move(r,p,a+b); land(r,p,a+b)


def snapshot(r):
    result={k:r[k] for k in ('code','mode','status','host','notice','log','created')}
    result['players']=[{k:p.get(k) for k in ('id','name','connected','cash','pos','active','jail')} for p in r['players']]
    if r['status']=='playing':
        result.update({k:r[k] for k in ('board','phase','round','dice','roll_id','auction','scores')}); result['turn_id']=r['players'][r['turn']]['id']
    return result
async def broadcast(r):
    data=json.dumps({'type':'state','room':snapshot(r)},ensure_ascii=False)
    for p in list(r['players']):
        ws=p.get('ws')
        if ws is not None and not ws.closed:
            try: await ws.send_str(data)
            except (ConnectionError,RuntimeError): pass

async def lobby(request):
    try:
        data=await request.json(); name=clean_name(data.get('name')); mode=data.get('mode')
        if mode=='create':
            code=code_new(); r={'code':code,'mode':'private','status':'lobby','host':None,'players':[],'notice':'Waiting for players','log':[],'created':time.time()}; rooms[code]=r
        elif mode=='join':
            code=str(data.get('code','')).strip().upper(); r=rooms.get(code)
            if not r or r['mode']!='private': raise ValueError('Private room not found. Check the code.')
            if r['status']!='lobby': raise ValueError('That game has already started.')
            if len(r['players'])>=MAX_PLAYERS: raise ValueError('That room is full.')
        elif mode=='public':
            r=next((x for x in rooms.values() if x['mode']=='public' and x['status']=='lobby' and len(x['players'])<MAX_PLAYERS),None)
            if not r:
                code=code_new(); r={'code':code,'mode':'public','status':'lobby','host':None,'players':[],'notice':'Waiting for players','log':[],'created':time.time()}; rooms[code]=r
        else: raise ValueError('Choose a room option.')
        if any(x['name'].casefold()==name.casefold() for x in r['players']): raise ValueError('That name is already in the room.')
        p={'id':secrets.token_hex(5),'token':secrets.token_urlsafe(32),'name':name,'connected':False,'ws':None,'active':True,'disconnected_at':time.time(),'last_seen':None}; r['players'].append(p)
        if not r['host']: r['host']=p['id']
        log(r,f'{name} joined the room.'); await broadcast(r)
        return web.json_response({'code':r['code'],'token':p['token'],'id':p['id'],'room':snapshot(r)},headers={'Cache-Control':'no-store'})
    except (ValueError,TypeError,json.JSONDecodeError) as e: return web.json_response({'error':str(e) or 'Invalid request.'},status=400)

def authenticate(data):
    code=str(data.get('code','')).strip().upper(); token=str(data.get('token',''))
    r=rooms.get(code)
    p=next((x for x in r['players'] if secrets.compare_digest(x['token'],token)),None) if r else None
    if not p: raise ValueError('Session not found. Return to the lobby.')
    return r,p

async def polling_session(request):
    try:
        data=await request.json()
        if not isinstance(data,dict): raise ValueError('Invalid request.')
        r,p=authenticate(data); p['last_seen']=time.time(); p['connected']=True; p['disconnected_at']=None
        if r['mode']=='public' and r['status']=='lobby' and len(r['players'])==MAX_PLAYERS and all(x['connected'] for x in r['players']): begin(r)
        return web.json_response({'type':'state','room':snapshot(r)},headers={'Cache-Control':'no-store'})
    except (ValueError,TypeError,json.JSONDecodeError) as e: return web.json_response({'error':str(e) or 'Invalid request.'},status=400)

async def polling_action(request):
    try:
        data=await request.json()
        if not isinstance(data,dict): raise ValueError('Invalid request.')
        r,p=authenticate(data); p['last_seen']=time.time(); p['connected']=True; p['disconnected_at']=None
        perform(r,p,data); await broadcast(r)
        return web.json_response({'type':'state','room':snapshot(r)},headers={'Cache-Control':'no-store'})
    except (ValueError,KeyError,TypeError,json.JSONDecodeError) as e: return web.json_response({'error':str(e) or 'Invalid request.'},status=400)

async def ws_handler(request):
    ws=web.WebSocketResponse(heartbeat=25,max_msg_size=8192); await ws.prepare(request); r=p=None
    try:
        first=await asyncio.wait_for(ws.receive(),timeout=10)
        if first.type!=WSMsgType.TEXT: return ws
        try: auth=json.loads(first.data); r=rooms.get(str(auth.get('code','')).upper()); p=next((x for x in r['players'] if secrets.compare_digest(x['token'],str(auth.get('token','')))),None) if r else None
        except (ValueError,TypeError,AttributeError): p=None
        if not p: await ws.send_json({'type':'error','message':'Session not found. Return to the lobby.'}); await ws.close(); return ws
        old=p.get('ws'); p['ws']=ws; p['connected']=True; p['disconnected_at']=None
        if old and old is not ws and not old.closed: await old.close(code=4001,message=b'Connected in another tab')
        await broadcast(r)
        if r['mode']=='public' and r['status']=='lobby' and len(r['players'])==MAX_PLAYERS and all(x['connected'] for x in r['players']): begin(r); await broadcast(r)
        async for msg in ws:
            if msg.type==WSMsgType.TEXT:
                try:
                    data=json.loads(msg.data)
                    if not isinstance(data,dict): raise ValueError('Invalid action.')
                    perform(r,p,data); await broadcast(r)
                    if data.get('type')=='leave': await ws.close(); break
                except (ValueError,KeyError,TypeError,json.JSONDecodeError) as e: await ws.send_json({'type':'error','message':str(e) or 'Invalid action.'})
            elif msg.type==WSMsgType.ERROR: break
    except asyncio.TimeoutError: await ws.close()
    finally:
        if p and p.get('ws') is ws:
            p['connected']=False; p['ws']=None; p['disconnected_at']=time.time()
            if r['players']: await broadcast(r)
    return ws

async def clean_stale(app):
    while True:
        await asyncio.sleep(15)
        for code,r in list(rooms.items()):
            changed=False
            for p in r['players']:
                if p['connected'] and p.get('last_seen') and not p.get('ws') and time.time()-p['last_seen']>12:
                    p['connected']=False; p['disconnected_at']=time.time(); changed=True
            if r['status']=='lobby':
                for p in list(r['players']):
                    if not p['connected'] and p.get('disconnected_at') and time.time()-p['disconnected_at']>90:
                        r['players'].remove(p); log(r,f"{p['name']} left after disconnecting."); changed=True
                if r['players'] and not any(p['id']==r['host'] for p in r['players']): r['host']=r['players'][0]['id']
                if not r['players'] and time.time()-r['created']>90: rooms.pop(code,None); continue
            elif r['status']=='playing':
                host=next((p for p in r['players'] if p['id']==r['host']),None)
                connected=next((p for p in r['players'] if p['connected'] and p['active']),None)
                if host and not host['connected'] and host.get('disconnected_at') and time.time()-host['disconnected_at']>90 and connected:
                    r['host']=connected['id']; log(r,f"{connected['name']} is now the host."); changed=True
                if not any(p['connected'] for p in r['players']) and all(p.get('disconnected_at') and time.time()-p['disconnected_at']>3600 for p in r['players']): rooms.pop(code,None); continue
            if changed: await broadcast(r)
async def on_start(app): app['cleaner']=asyncio.create_task(clean_stale(app))
async def on_cleanup(app):
    app['cleaner'].cancel()
    try: await app['cleaner']
    except asyncio.CancelledError: pass
async def index(request): return web.FileResponse(os.path.join(ROOT,'frontend','index.html'))
async def health(request): return web.json_response({'service':'desi-daulat-multiplayer','ok':True})
@web.middleware
async def identify_server(request, handler):
    try:
        response=await handler(request)
    except web.HTTPException as exc:
        response=exc
    response.headers['X-Desi-Daulat-Server']='multiplayer'
    response.headers['Cache-Control']='no-store'
    return response

app=web.Application(client_max_size=8192,middlewares=[identify_server]); app.router.add_get('/',index); app.router.add_get('/api/health',health); app.router.add_post('/api/lobby',lobby); app.router.add_get('/ws',ws_handler); app.router.add_post('/api/session',polling_session); app.router.add_post('/api/action',polling_action)
# Some preview gateways expose the website under a path prefix instead of a subdomain.
app.router.add_get('/{prefix:.+}/api/health',health); app.router.add_post('/{prefix:.+}/api/lobby',lobby); app.router.add_post('/{prefix:.+}/api/session',polling_session); app.router.add_post('/{prefix:.+}/api/action',polling_action); app.router.add_get('/{prefix:.+}/',index)
app.on_startup.append(on_start); app.on_cleanup.append(on_cleanup)
if __name__=='__main__': web.run_app(app,host='0.0.0.0',port=int(os.environ.get('PORT','8001')))
