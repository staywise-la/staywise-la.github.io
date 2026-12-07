"""Auditable English structured constraints. No amenity labels or keyword ranking."""
import math,re

WORDS={'zero':0,'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12,'thirteen':13,'fourteen':14,'fifteen':15,'sixteen':16,'seventeen':17,'eighteen':18,'nineteen':19,'twenty':20,'thirty':30,'forty':40,'fifty':50,'sixty':60,'seventy':70,'eighty':80,'ninety':90}
WORD=r'(?:'+ '|'.join(WORDS)+r'|hundred|thousand)'
NUMBER=rf'(?:\d[\d,]*(?:\.\d+)?|{WORD}(?:[ -]+(?:{WORD}|and))*)'
ALLOWED={'min_price','max_price','min_price_exclusive','max_price_exclusive','areas','exclude_areas','guests','bedrooms','nights','room_type'}
ROOMS=['Entire home/apt','Private room','Shared room','Hotel room']
GENERIC_WORDS={'i','we','a','an','the','need','want','find','looking','look','for','place','stay','rental','accommodation','apartment','house','home','somewhere','in','with','and','please','would','like','to','book','at','is','our','us','me','available','just','only','of','that','can','be','it','price','nightly','budget'}

def generic_request(text):
    return all(w in GENERIC_WORDS for w in re.findall(r'[a-z]+',text.lower()))

def number(text):
    text=text.lower().strip().strip('$').replace(',','')
    if re.fullmatch(r'\d+(?:\.\d+)?',text):return float(text)
    total=part=0
    for word in re.split(r'[ -]+',text):
        if word=='and':continue
        if word in WORDS:part+=WORDS[word]
        elif word=='hundred':part=max(1,part)*100
        elif word=='thousand':total+=max(1,part)*1000;part=0
        else:raise ValueError('無法辨識數字，請使用阿拉伯數字。')
    return float(total+part)

def validate(raw,areas):
    if not isinstance(raw,dict):raise ValueError('filters 必須是物件。')
    if set(raw)-ALLOWED:raise ValueError('未知篩選欄位：'+', '.join(sorted(set(raw)-ALLOWED)))
    out={}
    for k,v in raw.items():
        if v is None or v=='':continue
        if k in ['areas','exclude_areas']:
            if not isinstance(v,list) or len(v)>30 or any(not isinstance(x,str) or x not in areas for x in v):raise ValueError('地區必須從資料集地區清單選取。')
            if v:out[k]=list(dict.fromkeys(v))
        elif k.endswith('_exclusive'):
            if not isinstance(v,bool):raise ValueError('價格邊界必須為布林值。')
            out[k]=v
        elif k=='room_type':
            if v not in ROOMS:raise ValueError('不支援的房型。')
            out[k]=v
        else:
            if isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v):raise ValueError('篩選值必須為有限數字。')
            if v<0 or (k in ['guests','nights'] and v<1):raise ValueError('價格與臥室不可為負數，人數與晚數至少為 1。')
            if k in ['guests','bedrooms','nights'] and int(v)!=v:raise ValueError('人數、臥室與晚數須為整數。')
            out[k]=v
    if out.get('min_price',0)>out.get('max_price',float('inf')):raise ValueError('最低價格不能高於最高價格。')
    if 'min_price' in out and out.get('min_price')==out.get('max_price') and (out.get('min_price_exclusive') or out.get('max_price_exclusive')):raise ValueError('價格範圍沒有可行值。')
    if out.get('areas') and not set(out['areas'])-set(out.get('exclude_areas',[])):raise ValueError('選取與排除地區互相矛盾。')
    return out

def parse(query,areas):
    if not isinstance(query,str) or len(query)>1000:raise ValueError('請輸入 1,000 字元以內的英文需求。')
    q=query.replace('’',"'").replace('–','-').replace('—','-');spans=[];issues=[];f={};notes=[]
    def add_span(m):spans.append((m.start(),m.end()))
    def bound(key,value,exclusive=False):
        old=f.get(key)
        if old is None or (key=='min_price' and value>old) or (key=='max_price' and value<old):f[key]=value;f[key+'_exclusive']=exclusive
        elif value==old:f[key+'_exclusive']=f.get(key+'_exclusive',False) or exclusive
    if re.search(r'[\u4e00-\u9fff]',q):issues.append('文字查詢目前支援英文；介面與條件欄位可使用中文。')
    if re.search(r'[€£¥]|\b(?:EUR|GBP|RMB)\b',q,re.I):issues.append('價格目前使用美元，請改用 USD 每晚金額。')
    if re.search(r'\b(?:bathrooms?|bathrooms?|bath count|beds)\b',q,re.I):issues.append('目前數量條件支援入住人數與臥室數，不把床數或衛浴數當成臥室數。')
    invalid_price=bool(re.search(r'\b(?:total budget|total cost|budget for the (?:whole|entire) stay|per month|per week|weekly budget|monthly budget)\b|\$\s*\d[\d,.]*\s*(?:total|for the (?:whole|entire) stay|/\s*(?:week|month))',q,re.I))
    if invalid_price:issues.append('目前按歷史每晚報價篩選，請提供每晚預算；不將整段住宿、週租或月租預算直接換算。')
    if re.search(r'\b(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)\s+\d|\b20\d{2}-\d{1,2}-\d{1,2}\b|\b(?:check[- ]?in|check[- ]?out)\b',q,re.I):issues.append('本機歷史資料不能確認指定入住日期的空房；可用住宿晚數篩選最低／最高住宿限制。')
    if not invalid_price:
        for pat in [rf'\bbetween\s+\$?\s*(?P<lo>{NUMBER})\s+and\s+\$?\s*(?P<hi>{NUMBER})(?:\s*(?:USD|dollars?|per night|a night|/night))?',rf'\$\s*(?P<lo>\d[\d,.]*)\s*-\s*\$?\s*(?P<hi>\d[\d,.]*)(?:\s*(?:per night|a night|/night))?']:
            for m in re.finditer(pat,q,re.I):
                if any(a<=m.start()<b for a,b in spans):continue
                if '$' not in m[0] and not re.search(r'USD|dollars?|night',m[0],re.I):continue
                lo,hi=number(m['lo']),number(m['hi']);bound('min_price',lo);bound('max_price',hi);add_span(m)
        patterns=[('max_price',rf'\b(?P<op>under|below|less than|no more than|not more than|at most|up to|max(?:imum)?(?: nightly)?(?: price)?(?: of)?|budget(?: of| is|:)?|capped at)\s*(?P<currency>\$)?\s*(?P<n>{NUMBER})(?P<unit>\s*(?:USD|dollars?|per night|a night|/night))?'),('min_price',rf'\b(?P<op>above|over|more than|at least|minimum(?: price)?(?: of)?)\s*(?P<currency>\$)?\s*(?P<n>{NUMBER})(?P<unit>\s*(?:USD|dollars?|per night|a night|/night))?')]
        for key,pat in patterns:
            for m in re.finditer(pat,q,re.I):
                if any(a<=m.start()<b for a,b in spans):continue
                if not m['currency'] and not m['unit'] and not re.match(r'max|minimum price|budget|capped',m['op'],re.I):continue
                if re.match(r'\s*(?:bedrooms?|guests?|people|persons?|nights?|beds?)\b',q[m.end():],re.I):continue
                bound(key,number(m['n']),m['op'].lower() in ['under','below','less than','above','over','more than']);add_span(m)
        for m in re.finditer(rf'\$\s*(?P<n>{NUMBER})\s*(?:/\s*night|per night|a night|nightly)\b',q,re.I):
            if not any(a<=m.start()<b for a,b in spans):bound('max_price',number(m['n']));add_span(m)
        for m in re.finditer(r'\$\s*-\s*\d|\b(?:under|below|budget)\s*-\s*\$?\d',q,re.I):issues.append('價格不可為負數。')
    aliases={a:a for a in areas};aliases.update({k:v for k,v in {'DTLA':'Downtown','Downtown LA':'Downtown','Downtown Los Angeles':'Downtown'}.items() if v in areas})
    locspans=[]
    for alias,area in sorted(aliases.items(),key=lambda x:-len(x[0])):
        for m in re.finditer(r'(?<!\w)'+re.escape(alias)+r'(?!\w)',q,re.I):
            if any(a<m.end() and m.start()<b for a,b in locspans):continue
            prefix=q[max(0,m.start()-35):m.start()]
            if re.search(r'\b(?:near|around|close to|minutes? from|miles? from|walking distance (?:of|to))\s*$',prefix,re.I):issues.append(f'「{alias} 附近」沒有明確距離定義；請改選行政區，暫不支援景點距離或通勤時間。')
            if re.search(r'\b(?:prefer|ideally|preferably)\s*$',prefix,re.I):issues.append('地區偏好目前不能當硬條件自動套用；請確認要限制的地區。')
            key='exclude_areas' if re.search(r'\b(?:not in|outside|avoid|except|excluding)\s*$',prefix,re.I) else 'areas'
            f.setdefault(key,[]).append(area);locspans.append((m.start(),m.end()));add_span(m)
    for m in re.finditer(r'\b(?:anywhere in\s+)?(?:Los Angeles|LA)(?: County)?\b',q,re.I):
        if not any(a<=m.start()<b for a,b in locspans):add_span(m);locspans.append((m.start(),m.end()));notes.append('LA／Los Angeles 解讀為本資料集範圍；若要特定地區，請選地區欄位。')
    for m in re.finditer(r'\b(?:in|near|around)\s+([a-z][a-z -]{1,45})',q,re.I):
        if any(m.start()<b and a<m.end() for a,b in locspans):continue
        phrase=m[1].lower().strip()
        if not re.match(r'(?:a|an|the|my|our|this|that|which|it|one|town|house|home|bed|room|mind|advance|public|private|there|here|somewhere)\b',phrase):issues.append('有尚未辨識的地點敘述，請使用地區選單確認範圍。')
    for key,pat in [('bedrooms',rf'\b(?P<n>{NUMBER})\s*[- ]?bedrooms?\b'),('guests',rf'\b(?P<n>{NUMBER})\s*(?:guests?|people|persons?|adults?)\b'),('guests',rf'\b(?:sleeps|accommodates|room for|space for)\s+(?P<n>{NUMBER})\b'),('nights',rf'\b(?:for|stay(?:ing)?(?: for)?)\s+(?P<n>{NUMBER})\s*nights?\b')]:
        for m in re.finditer(pat,q,re.I):
            n=number(m['n'])
            if key=='bedrooms' and re.search(r'\b(?:at most|no more than|exactly|under|less than)\s*$',q[max(0,m.start()-25):m.start()],re.I):issues.append('臥室目前以至少幾間篩選；最多或恰好幾間請另行確認。');continue
            if n!=int(n):issues.append('人數、臥室與晚數請使用整數。');continue
            if key=='nights' and key in f and f[key]!=n:issues.append('住宿晚數有互相矛盾的敘述。')
            f[key]=max(f.get(key,0),int(n));add_span(m)
    for room,pat in [('Entire home/apt',r'\b(?:entire|whole)\s+(?:home|house|apartment|apt|place)\b'),('Private room',r'\bprivate room\b'),('Shared room',r'\bshared room\b'),('Hotel room',r'\bhotel room\b')]:
        for m in re.finditer(pat,q,re.I):
            if 'room_type' in f and f['room_type']!=room:issues.append('房型條件互相矛盾，請選一種房型。')
            f['room_type']=room;add_span(m)
    chars=list(q)
    for a,b in spans:chars[a:b]=' '*(b-a)
    semantic=re.sub(r'\s+',' ',''.join(chars)).strip(' ,.;:-')
    if re.search(r'\$|\b(?:budget|nightly price|price cap|cost per night|per week|per month)\b',semantic,re.I):issues.append('有尚未辨識的價格敘述，請用每晚最低／最高價格欄位明確指定。')
    try:f=validate(f,areas)
    except ValueError as e:issues.append(str(e))
    return dict(filters=f,semantic_query=semantic,issues=list(dict.fromkeys(issues)),notes=list(dict.fromkeys(notes)),recognized_spans=[dict(text=q[a:b],start=a,end=b) for a,b in sorted(spans)])

def merge(parsed,manual,areas):
    f=dict(parsed);m=validate(manual,areas)
    for key,v in m.items():
        if key.endswith('_exclusive'):continue
        if key in ['min_price','max_price']:
            old=f.get(key);stronger=old is None or (key=='min_price' and v>old) or (key=='max_price' and v<old)
            if stronger:f[key]=v;f[key+'_exclusive']=m.get(key+'_exclusive',False)
            elif old==v:f[key+'_exclusive']=f.get(key+'_exclusive',False) or m.get(key+'_exclusive',False)
        elif key in ['guests','bedrooms']:f[key]=max(f.get(key,0),v)
        elif key=='areas':
            if f.get(key):
                f[key]=sorted(set(f[key])&set(v))
                if not f[key]:raise ValueError('文字地區與選單地區沒有交集，請修正其中一項。')
            else:f[key]=v
        elif key=='exclude_areas':f[key]=sorted(set(f.get(key,[]))|set(v))
        elif key in f and f[key]!=v:raise ValueError('文字與欄位的 '+key+' 條件互相矛盾。')
        else:f[key]=v
    return validate(f,areas)

def matches(row,f):
    def finite(field):
        v=row.get(field);return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
    if f.get('areas') and row.get('neighbourhood') not in f['areas']:return False
    if row.get('neighbourhood') in f.get('exclude_areas',[]):return False
    if f.get('room_type') and row.get('room_type')!=f['room_type']:return False
    for key in ['min_price','max_price']:
        if key not in f:continue
        if not finite('price'):return False
        p=row['price'];bound=f[key];exclusive=f.get(key+'_exclusive',False)
        if key=='min_price' and (p<bound or (exclusive and p==bound)):return False
        if key=='max_price' and (p>bound or (exclusive and p==bound)):return False
    for key,field in [('guests','accommodates'),('bedrooms','bedrooms')]:
        if key in f and (not finite(field) or row[field]<f[key]):return False
    if 'nights' in f and (not finite('min_nights') or not finite('max_nights') or not row['min_nights']<=f['nights']<=row['max_nights']):return False
    if 'nights' in f and ('min_price' in f or 'max_price' in f) and (not finite('price_quote_nights') or row['price_quote_nights']!=f['nights']):return False
    return True

def select_groups(records,groups,filters):
    chosen={};physical=0
    for idx,g in enumerate(groups):
        members=[records[i] for i in g['members'] if matches(records[i],filters)];physical+=len(members)
        if not members:continue
        chosen[idx]=next((r for r in members if r['id']==g['canonical_id']),min(members,key=lambda r:r['id']))
    return chosen,physical
