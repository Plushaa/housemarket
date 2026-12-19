"""Fictional input for visual and numerical QA, never local market evidence."""
from copy import deepcopy
def make_case():
    subject={'city':'Батайск','submarket':'Условный микрорайон','address':'Батайск / демонстрационный объект','area_m2':120,'land_sotka':4,'segment':'готовый жилой дом с участком','rights':'целый дом и участок','condition':'жилое','material':'кирпич','gas':'подключен','water':'центральная','sewer':'септик','unknown_critical':[],'provenance':{'all':'Вымышленные данные для проверки шаблона'}}
    configs=[('A','cian',10000000,{'area_m2':110,'land_sotka':5,'condition':'лучше'}),('B','avito',9300000,{'area_m2':115,'land_sotka':3.5}),('C','cian',10200000,{'condition':'лучше','land_sotka':3.8}),('D','avito',9700000,{}),('E','cian',9600000,{})]
    comps=[]
    for name,source,price,diff in configs:
        c={k:v for k,v in subject.items() if k not in ['address','provenance','unknown_critical']};c.update(diff)
        c.update(id=name,source=source,url='https://example.invalid/'+name,price_ask_rub=price,observed_at='2026-11-06',title=f'Условный дом {name} · {c["area_m2"]} м² · {c["land_sotka"]} сот.',review={'decision':'core','rationale':'Вымышленный аналог для проверки вычислений и макета. Не получен с площадки.','differences':list(diff),'equivalence_evidence':{}})
        comps.append(c)
    values=[('A','area_m2',200000),('A','land_sotka',-300000),('A','condition',-400000),('B','area_m2',100000),('B','land_sotka',200000),('C','condition',-600000),('C','land_sotka',100000)]
    adjustments=[{'comparable_id':i,'factor':f,'overlap_group':f,'unit':'rub','low':v-50000,'value':v,'high':v+50000,'evidence_ids':['DEMO']} for i,f,v in values]
    return {'schema_version':1,'demo':True,'as_of':'2026-11-06','subject':subject,
        'collection':{'sources':{s:{'status':'complete','observed_at':'2026-11-06T12:00:00+03:00','cards_read':sum(c['source']==s for c in comps),'query_urls':['https://example.invalid/search'],'scope':'Демонстрация; живой поиск не выполнялся'} for s in ['avito','cian']}},
        'comparables':comps,'evidence':[{'id':'DEMO','kind':'illustrative','summary':'Все суммы и поправки в этом PDF вымышлены. Служат только проверке программы и оформления.','sources':['A','B','C'],'status':'scenario'}], 'adjustments':adjustments,
        'negotiation':[{'label':'Без снижения','discount':0,'basis':'scenario'},{'label':'Иллюстрация торга 3%','discount':.03,'basis':'scenario'},{'label':'Иллюстрация торга 5%','discount':.05,'basis':'scenario'}],
        'recommendation':{'asking_price_rub':9700000,'rationale':'Условная цена размещения для демонстрации. Для настоящего дома не применима.','comparable_ids':['D','E'],'review_triggers':['Изменились предложения ближайших конкурентов.','Получены реальные предложения покупателей или новые сведения о доме.']}}
