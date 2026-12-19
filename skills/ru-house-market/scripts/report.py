"""HouseMarket analytical report: bundled Source Sans 3, graphite headings and grid tables."""
from pathlib import Path
import json
from html import escape
from engine import analyze, CaseError
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, Flowable, Image
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4

INK=colors.HexColor('#20262D')
HEAD=colors.HexColor('#303D46')
MUTED=colors.HexColor('#46515C')
LINE=colors.HexColor('#CFD5DA')
PALE=colors.HexColor('#F0F3F4')
LABELS={'city':'Город','submarket':'Микрорайон / локальный рынок','address':'Адрес','area_m2':'Площадь дома, м²','land_sotka':'Участок, сот.','segment':'Сегмент','rights':'Права','condition':'Состояние','material':'Материал','gas':'Газ','water':'Вода','sewer':'Канализация'}

def fonts():
    font_dir=Path(__file__).resolve().parent.parent/'assets'/'fonts'
    paths={
        'HM-Text':font_dir/'SourceSans3-Regular.ttf',
        'HM-TextBold':font_dir/'SourceSans3-Semibold.ttf',
        'HM-Serif':font_dir/'SourceSans3-Semibold.ttf',
        'HM-SerifBold':font_dir/'SourceSans3-Semibold.ttf',
    }
    for name,path in paths.items():
        if not path.is_file():raise RuntimeError('Missing bundled Source Sans 3 font: '+str(path))
        pdfmetrics.registerFont(TTFont(name,str(path)))
    pdfmetrics.registerFontFamily('HM-Text',normal='HM-Text',bold='HM-TextBold',italic='HM-Text',boldItalic='HM-TextBold')
    pdfmetrics.registerFontFamily('HM-Serif',normal='HM-Serif',bold='HM-SerifBold',italic='HM-Serif',boldItalic='HM-SerifBold')

def clean(s):
    return str(s if s is not None else 'не подтверждено').replace('₽','руб.').replace('—','-').replace('–','-').replace('…','...')

def rub(n):return 'не определено' if n is None else f'{n:,.0f}'.replace(',',' ')+' руб.'
def million(n):return f'{n/1_000_000:.2f}'.replace('.',',')+' млн руб.'

class Rule(Flowable):
    def __init__(self,width,weight=.6):super().__init__();self.width=width;self.height=12;self.weight=weight
    def draw(self):self.canv.setStrokeColor(INK if self.weight>1 else LINE);self.canv.setLineWidth(self.weight);self.canv.line(0,6,self.width,6)

class PriceChart(Flowable):
    def __init__(self,rows,width):super().__init__();self.rows=rows;self.width=width;self.height=46+len(rows)*30
    def draw(self):
        c=self.canv;vals=[r['adjusted_rub'] for r in self.rows]
        pad=max((max(vals)-min(vals))*.18,60000);lo=min(vals)-pad;hi=max(vals)+pad
        left=98;right=self.width-144
        def x(v):return left+(v-lo)/(hi-lo)*(right-left)
        c.setFont('HM-Text',12.5);c.setFillColor(INK)
        c.drawString(left,self.height-10,f'{lo/1e6:.2f}'.replace('.',','));c.drawRightString(right,self.height-10,f'{hi/1e6:.2f}'.replace('.',','))
        for i,r in enumerate(self.rows):
            y=self.height-36-i*30
            c.setFillColor(INK);c.setFont('HM-Text',12.5);c.drawString(0,y-3,clean(r['id'])[:19])
            c.setStrokeColor(LINE);c.setLineWidth(.5);c.line(left,y,right,y)
            c.setFillColor(INK);c.circle(x(r['adjusted_rub']),y,3.8,fill=1,stroke=0)
            c.setFont('HM-TextBold',12.5);c.drawRightString(self.width,y-3,million(r['adjusted_rub']))

def render(case,result,out,case_dir):
    if analyze(case)!=result:raise CaseError('Result is stale or edited; recompute before PDF')
    fonts();W,H=A4;M=50;body=W-2*M
    styles={
        'body':ParagraphStyle('body',fontName='HM-Text',fontSize=14,leading=20,textColor=INK,spaceAfter=8),
        'small':ParagraphStyle('small',fontName='HM-Text',fontSize=12.5,leading=17.75,textColor=INK,spaceAfter=7),
        'table':ParagraphStyle('table',fontName='HM-Text',fontSize=12.5,leading=17,textColor=INK),
        'th':ParagraphStyle('th',fontName='HM-TextBold',fontSize=12.5,leading=17,textColor=INK),
        'h1':ParagraphStyle('h1',fontName='HM-Serif',fontSize=26,leading=33,textColor=HEAD,spaceAfter=15,keepWithNext=True),
        'h2':ParagraphStyle('h2',fontName='HM-SerifBold',fontSize=17,leading=23,textColor=HEAD,spaceBefore=10,spaceAfter=8,keepWithNext=True),
        'hero':ParagraphStyle('hero',fontName='HM-Serif',fontSize=32,leading=40,textColor=HEAD,spaceAfter=16),
        'value':ParagraphStyle('value',fontName='HM-Serif',fontSize=36,leading=44,textColor=HEAD,spaceAfter=8),
        'label':ParagraphStyle('label',fontName='HM-TextBold',fontSize=12.5,leading=17.75,textColor=INK,spaceAfter=8),
        'section':ParagraphStyle('section',fontName='HM-Text',fontSize=12.5,leading=17.75,textColor=INK,spaceAfter=10,keepWithNext=True)}
    def plain(s):return escape(clean(s))
    def p(s,style='body'):return Paragraph(str(s),styles[style])
    def text(s,style='body'):return p(plain(s),style)
    def heading(num,title):return [text(num+'. '+title,'h1')]
    def table(rows,widths=None,numeric=(),compact=False):
        cells=[]
        for i,row in enumerate(rows):
            cells.append([])
            for j,v in enumerate(row):
                style=styles['th' if i==0 else 'table']
                if j in numeric:style=ParagraphStyle(f'num-{i}-{j}',parent=style,alignment=TA_RIGHT)
                cells[-1].append(Paragraph(plain(v),style))
        t=Table(cells,colWidths=widths or [body/len(rows[0])]*len(rows[0]),repeatRows=1,hAlign='LEFT')
        pad=6 if compact else 9
        t.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),pad),('BOTTOMPADDING',(0,0),(-1,-1),pad),('BACKGROUND',(0,0),(-1,0),PALE),('LINEBELOW',(0,0),(-1,0),.65,INK),('GRID',(0,0),(-1,-1),.45,LINE)]))
        return t
    def note(s):
        t=Table([[text(s,'small')]],colWidths=[body]);t.setStyle(TableStyle([('LINEBEFORE',(0,0),(-1,-1),1.4,INK),('LEFTPADDING',(0,0),(-1,-1),12),('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3)]));return t
    def link(url,label):return p(f'<link href="{escape(url,quote=True)}" color="#3F3F3F"><u>{plain(label)}</u></link>','small')
    demo=result['status']=='demo'
    status={'demo':'ДЕМОНСТРАЦИОННЫЙ ОТЧЁТ','draft':'ПРЕДВАРИТЕЛЬНОЕ ИССЛЕДОВАНИЕ','ready':'ИССЛЕДОВАНИЕ РЫНКА'}[result['status']]
    title=Table([[text('ИССЛЕДОВАНИЕ РЫНКА','label')],
                 [p('Дом и участок.<br/>Цена продажи','hero')],
                 [text(case['subject'].get('city',''),'body')]],colWidths=[body])
    title.setStyle(TableStyle([('LINEBEFORE',(0,0),(0,-1),2.5,HEAD),('LEFTPADDING',(0,0),(-1,-1),18),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),0),('BOTTOMPADDING',(0,0),(-1,-1),0)]))
    story=[text('HOUSEMARKET','section'),Rule(body,1.4),Spacer(1,23),title,Spacer(1,14),text(status,'label'),Spacer(1,5)]
    photo=case['subject'].get('photo')
    if photo:
        f=(Path(case_dir)/photo).resolve()
        if Path(case_dir).resolve() not in f.parents:raise CaseError('Photo path escapes case directory')
        im=Image(str(f));im._restrictSize(body,125);story.extend([im,Spacer(1,12)])
    rec=result.get('recommendation')
    subject=case['subject']
    area='не подтверждена' if subject.get('area_m2') is None else str(subject['area_m2'])+' м²'
    land='не подтверждён' if subject.get('land_sotka') is None else str(subject['land_sotka'])+' сот.'
    story.append(table([['Объект','Дата исследования'],[area+' / '+land,case['as_of']]],[body*.55,body*.45]))
    if subject.get('address'):story.append(text(subject['address'],'small'))
    story.extend([Spacer(1,19),text('ЦЕНОВОЙ ОРИЕНТИР ПО АНАЛОГАМ','label'),text(rub(result['offer_center_rub']),'value')])
    story.append(text('Размещение: '+(rub(rec['asking_price_rub']) if rec else 'не определено')))
    story.append(text('Приведённые цены: '+rub(result['offer_spread_rub'][0])+' - '+rub(result['offer_spread_rub'][1])))
    if rec:story.append(text(rec['rationale'],'small'))
    story.extend([Spacer(1,12),text('Основа анализа','h2'),text('Сопоставление полных цен дома с участком, поправки на существенные различия и сценарии переговоров.'),Spacer(1,8),note('Все объекты и суммы в этом примере вымышлены. Документ демонстрирует оформление и работу расчёта.' if demo else 'Цены предложений и цены сделок различаются. Допущения и ограничения изложены в заключительном разделе.'),PageBreak()])
    story+=heading('01','Объект и исходные данные')
    story.append(table([['Характеристика','Значение']]+[[LABELS[k],case['subject'].get(k)] for k in LABELS],[body*.43,body*.57],compact=True))
    story.extend([Spacer(1,16),text('Источники и охват','h2')])
    rows=[['Площадка','Прочитано','Границы исследования']]
    for source,info in result.get('collection',{}).get('sources',{}).items():
        scope=info.get('scope','не указаны')
        if isinstance(scope,dict):scope='; '.join(f'{k}: {v}' for k,v in scope.items())
        rows.append([{'avito':'Авито','cian':'Циан'}.get(source,source),str(info.get('cards_read','-')),scope])
    story.append(table(rows,[body*.17,body*.17,body*.66],numeric=(1,),compact=True))
    story.extend([Spacer(1,14),note('Охват относится к указанным запросам и прочитанным карточкам. Он не означает, что исследованы все дома города. Ограничения приведены в конце отчёта.'),PageBreak()])
    story+=heading('02','Анализ рыночных предложений')
    story.append(text('Сначала сравниваем полную цену дома с участком. Затем учитываем существенные различия каждого аналога.'))
    rows=[['Аналог / площадка','Объявление','После поправок']]
    for r in result['audit']:rows.append([r['id']+' / '+{'avito':'Авито','cian':'Циан'}.get(r['source'],r['source']),rub(r['price_ask_rub']),rub(r['adjusted_rub'])])
    story.append(table(rows,[body*.34,body*.33,body*.33],numeric=(1,2)))
    story.extend([Spacer(1,19),text('Сравнение приведённых цен','h2'),PriceChart(result['audit'],body),Spacer(1,10)])
    by_id={c['id']:c for c in case['comparables']}
    for r in result['audit']:
        c=by_id[r['id']]
        label=r['id']+' / '+(c.get('title') or c.get('address') or c['city'])
        block=[p(plain(label)+f'  <link href="{escape(r["url"],quote=True)}" color="#3F3F3F"><u>Объявление</u></link>','small')]
        if c.get('photos'):
            f=(Path(case_dir)/c['photos'][0]).resolve()
            if Path(case_dir).resolve() not in f.parents:raise CaseError('Comparable photo escapes case directory')
            im=Image(str(f));im._restrictSize(body,110);block.append(im)
        story.append(KeepTogether(block))
    story.append(PageBreak());story+=heading('03','Расчёт ценовых ориентиров')
    story.append(text('Приведённая цена = цена объявления + поправки. Проценты считаются от исходной цены. Земля уже включена в стоимость объекта.','small'))
    for r in result['audit']:
        block=[text(r['id']+' / '+rub(r['price_ask_rub']),'h2')]
        rows=[['Фактор','Поправка, руб.','Интервал, тыс. руб.','Основание']]
        def thousands(n):return f'{n/1000:,.3f}'.replace(',',' ').rstrip('0').rstrip('.').replace('.',',')
        for a in r['adjustments']:rows.append([LABELS.get(a['factor'],a['factor']),('+' if a['value_rub']>0 else '')+rub(a['value_rub']).replace(' руб.',''),thousands(a['low_rub'])+' ... '+thousands(a['high_rub']),', '.join(a['evidence_ids'])+(' / сценарий' if not a['supported'] else '')])
        if len(rows)>1:
            block.append(table(rows,[body*.26,body*.23,body*.27,body*.24],numeric=(1,2),compact=True))
            block.extend([p('<b>Результат: '+plain(rub(r['adjusted_rub']))+'</b>'),Spacer(1,3)])
        else:
            block=[p('<b>'+plain(r['id'])+'.</b> Цена '+plain(rub(r['price_ask_rub']))+'; поправки 0 руб.; <b>результат '+plain(rub(r['adjusted_rub']))+'</b>'),Spacer(1,7)]
        if not demo:block.append(text(r['rationale'],'small'))
        story.append(KeepTogether(block))
    story.extend([Spacer(1,8),Rule(body,1.4),text('Медиана основной группы: '+rub(result['offer_center_rub']),'h2'),PageBreak()])
    story+=heading('04','Сценарии цены и рекомендации')
    rows=[['Сценарий','Торг','Расчётный ориентир']]
    for s in result['sale_scenarios']:rows.append([s['label']+(' / допущение' if s['basis']=='scenario' else ' / подтверждено'),f'{s["discount"]*100:g}%',rub(s['center_rub'])])
    if len(rows)>1:story.append(table(rows,[body*.46,body*.13,body*.41],numeric=(1,2)))
    else:story.append(note('Данных для расчёта торга нет. Цена сделки не определена.'))
    story.extend([Spacer(1,16),text('Анализ устойчивости результата','h2'),text('Поочерёдно исключаем каждый аналог и повторяем расчёт медианы.','small')])
    rows=[['Исключён аналог','Новая медиана','Изменение']]
    for x in result['leave_one_out']:rows.append([x['excluded_id'],rub(x['center_rub']),rub(x['delta_rub'])])
    if len(rows)>1:story.append(table(rows,numeric=(1,2),compact=True))
    story.extend([Spacer(1,12),text('Границы при изменении поправок','h2'),text(rub(result['adjustment_scenario_rub'][0])+' - '+rub(result['adjustment_scenario_rub'][1]))])
    if rec:
        story.append(text('Условия пересмотра рекомендации','h2'))
        for t in rec.get('review_triggers',[]):story.append(text('• '+t))
    story.extend([Spacer(1,9),note('Разброс цен не является доверительным интервалом или обещанной точностью. Снятие объявления не подтверждает продажу.'),PageBreak()])
    story+=heading('05','Основания и ограничения')
    for e in case.get('evidence',[]):
        story.extend([text(e['id']+' / '+e['kind'],'h2'),text(e['summary'])])
        for ref in e['sources']:story.append(link(by_id[ref]['url'] if ref in by_id else ref,'Источник: '+ref))
    if result['warnings']:
        story.extend([Spacer(1,10),text('Допущения и ограничения','h2')])
        for w in result['warnings']:
            for k,v in LABELS.items():w=w.replace('по '+k,'по признаку «'+v.lower()+'»').replace('поправка '+k,'поправка: '+v.lower())
            story.append(text('• '+w,'small'))
    if result['excluded']:
        story.extend([text('Вне основной группы','h2'),table([['Объект','Причина']]+[[r['id'],r['reason']] for r in result['excluded']],[body*.25,body*.75])])
    story.extend([Spacer(1,15),Rule(body),text('ВОСПРОИЗВОДИМОСТЬ','label'),text('Числа сверены повторным расчётом. Исходные значения и арифметика сохранены в result.json и audit.csv.','small'),text('SHA-256 исходных данных: '+result['input_sha256'],'small')])
    def page(c,doc):
        c.saveState();c.setStrokeColor(LINE);c.setLineWidth(.5);c.line(M,49,W-M,49)
        c.setFillColor(MUTED);c.setFont('HM-Text',10);c.drawString(M,32,'HOUSEMARKET  /  '+case['as_of'])
        c.drawRightString(W-M,32,f'{doc.page:02d}')
        if demo:c.setFont('HM-Text',10);c.drawCentredString(W/2,16,'Демонстрационные данные. Не оценка реального дома.')
        c.restoreState()
    out=Path(out);out.parent.mkdir(parents=True,exist_ok=True)
    SimpleDocTemplate(str(out),pagesize=A4,leftMargin=M,rightMargin=M,topMargin=43,bottomMargin=70,title='Аналитический отчёт о цене продажи дома',author='HouseMarket').build(story,onFirstPage=page,onLaterPages=page)
    return str(out)
