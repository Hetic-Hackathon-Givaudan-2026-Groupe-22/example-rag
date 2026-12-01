#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SILLAGE Japan V2 -- food/flavour mentions, product associations, dated evidence.
Standard-library only. Creates a NEW SQLite database, never edits V1 or source CSV.
This is exploratory lexical evidence, not gold-standard ingredient verification.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, re, shutil, sqlite3, sys, unicodedata
from pathlib import Path
from collections import Counter, defaultdict
from datetime import date, datetime, timezone, timedelta

SEEDS = [
# stable_name, type, aliases (not claims; a multilingual matching vocabulary)
('MATCHA','FLAVOR','抹茶|まっちゃ|マッチャ|matcha'),
('PISTACHIO','FLAVOR','ピスタチオ|ぴすたちお|pistachio'),
('DUBAI_CHOCOLATE','CONFECTIONERY_TREND','ドバイチョコレート|ドバイチョコ|ドバイ・チョコ|dubai chocolate'),
('CHOCOLATE','FLAVOR','チョコレート|チョコ|ショコラ|chocolate'),
('COCOA','FLAVOR','ココア|カカオ|cocoa|cacao'),
('YUZU','FLAVOR','ゆず|ユズ|柚子|yuzu'),
('LEMON','FLAVOR','レモン|檸檬|lemon'),
('LIME','FLAVOR','ライム|lime'),
('ORANGE','FLAVOR','オレンジ|orange'),
('APPLE','FLAVOR','りんご|リンゴ|林檎|アップル|apple'),
('STRAWBERRY','FLAVOR','いちご|イチゴ|苺|ストロベリー|strawberry'),
('RASPBERRY','FLAVOR','ラズベリー|raspberry'),
('BLUEBERRY','FLAVOR','ブルーベリー|blueberry'),
('BLACKBERRY','FLAVOR','ブラックベリー|blackberry'),
('GRAPE','FLAVOR','ぶどう|ブドウ|葡萄|グレープ|grape'),
('GRAPEFRUIT','FLAVOR','グレープフルーツ|grapefruit'),
('PEACH','FLAVOR','もも|モモ|桃|白桃|ピーチ|peach'),
('MANGO','FLAVOR','マンゴー|mango'),
('PINEAPPLE','FLAVOR','パイナップル|パインアップル|パイン|pineapple'),
('BANANA','FLAVOR','バナナ|banana'),
('COCONUT','FLAVOR','ココナッツ|ココナツ|coconut'),
('PASSION_FRUIT','FLAVOR','パッションフルーツ|passion fruit'),
('LYCHEE','FLAVOR','ライチ|lychee'),
('CHERRY','FLAVOR','さくらんぼ|チェリー|cherry'),
('MELON','FLAVOR','メロン|melon'),
('WATERMELON','FLAVOR','すいか|スイカ|西瓜|watermelon'),
('KIWI','FLAVOR','キウイ|キウイフルーツ|kiwi'),
('FIG','FLAVOR','いちじく|イチジク|無花果|fig'),
('POMEGRANATE','FLAVOR','ざくろ|ザクロ|石榴|pomegranate'),
('ACAI','FLAVOR','アサイー|アサイ|acai|açaí'),
('UBE','FLAVOR','ウベ|ube'),
('BLACK_SESAME','FLAVOR','黒ごま|黒ゴマ|黒胡麻|ブラックセサミ|black sesame'),
('SESAME','FLAVOR','ごま|ゴマ|胡麻|セサミ|sesame'),
('SHISO','FLAVOR','しそ|シソ|紫蘇|shiso'),
('GINGER','FLAVOR','しょうが|ショウガ|生姜|ジンジャー|ginger'),
('CINNAMON','FLAVOR','シナモン|肉桂|ニッキ|cinnamon'),
('VANILLA','FLAVOR','バニラ|vanilla'),
('MINT','FLAVOR','ミント|ペパーミント|スペアミント|mint'),
('BASIL','FLAVOR','バジル|basil'),
('ROSEMARY','FLAVOR','ローズマリー|rosemary'),
('LAVENDER','FLAVOR','ラベンダー|lavender'),
('ROSE','FLAVOR','ローズ|薔薇|rose'),
('ROSEHIP','FLAVOR','ローズヒップ|rosehip'),
('SAKURA','FLAVOR','さくら|サクラ|桜|sakura'),
('HONEY','FLAVOR','はちみつ|ハチミツ|蜂蜜|ハニー|honey'),
('MAPLE','FLAVOR','メープル|メイプル|maple'),
('CARAMEL','FLAVOR','キャラメル|caramel'),
('BROWN_SUGAR','FLAVOR','黒糖|ブラウンシュガー|brown sugar'),
('MOLASSES','FLAVOR','黒蜜|くろみつ'),
('SALT','FLAVOR','塩|ソルト|salt'),
('COFFEE','FLAVOR','コーヒー|coffee'),
('MILK','FLAVOR','ミルク|牛乳|milk'),
('CHEESE','FLAVOR','チーズ|cheese'),
('YOGURT','FLAVOR','ヨーグルト|yogurt'),
('CREAM','FLAVOR','クリーム|cream'),
('BUTTER','FLAVOR','バター|butter'),
('ALMOND','FLAVOR','アーモンド|almond'),
('HAZELNUT','FLAVOR','ヘーゼルナッツ|hazelnut'),
('CASHEW','FLAVOR','カシューナッツ|cashew'),
('WALNUT','FLAVOR','くるみ|クルミ|胡桃|walnut'),
('PEANUT','FLAVOR','ピーナッツ|落花生|らっかせい|peanut'),
('CHESTNUT','FLAVOR','栗|くり|マロン|chestnut'),
('HOJICHA','FLAVOR','ほうじ茶|焙じ茶|ホウジチャ|hojicha'),
('GREEN_TEA','FLAVOR','緑茶|グリーンティー|green tea'),
('BLACK_TEA','FLAVOR','紅茶|ブラックティー|black tea'),
('OOLONG_TEA','FLAVOR','烏龍茶|ウーロン茶|ウーロン|oolong'),
('CHAMOMILE','FLAVOR','カモミール|カミツレ|chamomile'),
('MISO','FERMENTED_FOOD','味噌|みそ|ミソ|miso'),
('KIMCHI','FERMENTED_FOOD','キムチ|kimchi'),
('GOCHUJANG','FERMENTED_FOOD','コチュジャン|ゴチュジャン|gochujang'),
('KOMBUCHA','FERMENTED_FOOD','コンブチャ|kombucha'),
('KEFIR','FERMENTED_FOOD','ケフィア|kefir'),
('KOJI','FERMENTED_FOOD','麹|こうじ|コウジ|米こうじ|koji'),
('TEMPEH','FERMENTED_FOOD','テンペ|tempeh'),
('NATTO','FERMENTED_FOOD','納豆|natto'),
('TAHINI','FOOD_INGREDIENT','タヒニ|tahini'),
('SPIRULINA','FOOD_INGREDIENT','スピルリナ|spirulina'),
('SOURDOUGH','FOOD_TREND','サワードウ|サワードー|sourdough'),
('BIRRIA','FOOD_TREND','ビリア|birria'),
('PANDAN','FLAVOR','パンダン|pandan'),
('JACKFRUIT','FLAVOR','ジャックフルーツ|jackfruit'),
('BLACK_GARLIC','FOOD_INGREDIENT','黒にんにく|黒ニンニク|black garlic'),
('GARLIC','FLAVOR','にんにく|ニンニク|大蒜|ガーリック|garlic'),
('TRUFFLE','FLAVOR','トリュフ|truffle'),
('UMAMI','TASTE','うま味|旨味|旨み|umami'),
('CHILI','FLAVOR','唐辛子|とうがらし|トウガラシ|チリ|chili'),
('WASABI','FLAVOR','わさび|ワサビ|山葵|wasabi'),
('UME','FLAVOR','梅|うめ|ウメ|梅干し|ume'),
('CITRUS_SUDACHI','FLAVOR','すだち|スダチ|酢橘'),
('CITRUS_SHIKUWASA','FLAVOR','シークワーサー|シークァーサー|シークヮーサー'),
('HIBISCUS','FLAVOR','ハイビスカス|hibiscus'),
('EARL_GREY','FLAVOR','アールグレイ|earl grey'),
('VINEGAR','FLAVOR','黒酢|りんご酢|酢|ビネガー|vinegar'),
]
# Distinct English keys prevent conflating a flavour (e.g. pistachio) with
# a product type (e.g. Dubai chocolate). A product may have BOTH links.
GENERIC_MEXT = {'加工品','缶詰','その他','洋風料理','和風料理','中国料理','調理済み流通食品','生','調製','水煮','乾','ゆで','粉','野菜','果実','（でん粉製品）','＜菓子類＞','漬物','冷凍食品','調理食品','その他食品類','食品','菓子','飲料','調味料'}

FIELDS_CAA = ('product_name_ja','food_description_ja','functional_ingredient_source_ja','functional_component_ja')
DATE_SNAPSHOT = '2026-11-30'

def norm(s):
    return unicodedata.normalize('NFKC', str(s or '')).strip().casefold()

def valid_alias(s):
    s=norm(s)
    if not s or len(s)<2 or s in GENERIC_MEXT: return False
    if re.fullmatch(r'[^a-zA-Z\u3040-\u30ff\u3400-\u9fff]+',s):return False
    # single-character Japanese words cannot be reliably found inside product names
    return True

def make_hash(value): return hashlib.sha1(value.encode('utf-8')).hexdigest()[:12]

def iso_month(s): return str(s)[:7]+'-01'

def month_add(s, n=1):
    y,m = map(int,s[:7].split('-')); k=y*12+m-1+n
    return f'{k//12:04d}-{k%12+1:02d}-01'

def weeks_between(start,end):
    d=date.fromisoformat(start); stop=date.fromisoformat(end)
    d=d-timedelta(days=d.weekday())
    while d<=stop:
        yield d.isoformat();d+=timedelta(days=7)

def set_up(c):
    c.executescript('''
    CREATE TABLE flavor_concepts_v2(
      flavor_id TEXT PRIMARY KEY,canonical_name TEXT NOT NULL,
      concept_type TEXT NOT NULL,origin_rule TEXT NOT NULL,
      is_approved INTEGER NOT NULL DEFAULT 0,review_status TEXT NOT NULL DEFAULT 'AUTO_CANDIDATE');
    CREATE TABLE flavor_aliases_v2(
      flavor_id TEXT NOT NULL REFERENCES flavor_concepts_v2(flavor_id),
      alias_ja TEXT NOT NULL,normalized_alias TEXT NOT NULL,
      alias_source TEXT NOT NULL,PRIMARY KEY(flavor_id,normalized_alias));
    CREATE TABLE flavor_mentions_v2(
      mention_id TEXT PRIMARY KEY,flavor_id TEXT NOT NULL REFERENCES flavor_concepts_v2(flavor_id),
      source TEXT NOT NULL,source_record_id TEXT NOT NULL,
      source_field TEXT NOT NULL,matched_alias TEXT NOT NULL,
      match_start INTEGER NOT NULL,context_text TEXT,
      relation_type TEXT NOT NULL,quality_tier TEXT NOT NULL,
      country_iso2 TEXT NOT NULL CHECK(country_iso2='JP'),geo_basis TEXT NOT NULL,
      evidence_date TEXT,date_type TEXT,product_name_ja TEXT,company_name_ja TEXT,
      product_form_class TEXT,source_url TEXT,
      approval_status TEXT NOT NULL DEFAULT 'LEXICAL_CANDIDATE',
      UNIQUE(flavor_id,source,source_record_id,source_field,match_start,matched_alias));
    CREATE TABLE flavor_product_links_v2(
      flavor_id TEXT NOT NULL REFERENCES flavor_concepts_v2(flavor_id),
      source TEXT NOT NULL,source_record_id TEXT NOT NULL,
      country_iso2 TEXT NOT NULL CHECK(country_iso2='JP'),geo_basis TEXT NOT NULL,
      evidence_date TEXT,date_type TEXT,product_name_ja TEXT,company_name_ja TEXT,
      product_form_class TEXT,product_category_ja TEXT,
      best_relation_type TEXT NOT NULL,mention_fields TEXT NOT NULL,
      matched_aliases TEXT NOT NULL,source_url TEXT,approval_status TEXT NOT NULL DEFAULT 'LEXICAL_CANDIDATE',
      PRIMARY KEY(flavor_id,source,source_record_id));
    CREATE TABLE flavor_associations_v2(
      source TEXT NOT NULL,source_record_id TEXT NOT NULL,
      flavor_id_a TEXT NOT NULL REFERENCES flavor_concepts_v2(flavor_id),
      flavor_id_b TEXT NOT NULL REFERENCES flavor_concepts_v2(flavor_id),
      country_iso2 TEXT NOT NULL CHECK(country_iso2='JP'),geo_basis TEXT NOT NULL,
      evidence_date TEXT,product_name_ja TEXT,company_name_ja TEXT,
      association_type TEXT NOT NULL DEFAULT 'CO_MENTION_IN_SAME_RECORD',
      approval_status TEXT NOT NULL DEFAULT 'LEXICAL_CANDIDATE',
      PRIMARY KEY(source,source_record_id,flavor_id_a,flavor_id_b));
    CREATE TABLE flavor_discovery_review_v2(
      discovery_id TEXT PRIMARY KEY,source_record_id TEXT NOT NULL,
      source_field TEXT NOT NULL,product_name_ja TEXT,cue TEXT NOT NULL,
      phrase_before_cue TEXT NOT NULL,context_text TEXT,
      country_iso2 TEXT NOT NULL,evidence_date TEXT,
      status TEXT NOT NULL DEFAULT 'NEW_FLAVOR_CANDIDATE_REVIEW');
    CREATE TABLE flavor_monthly_activity_v2(
      flavor_id TEXT NOT NULL REFERENCES flavor_concepts_v2(flavor_id),
      country_iso2 TEXT NOT NULL CHECK(country_iso2='JP'),geo_basis TEXT NOT NULL,
      month_start TEXT NOT NULL,notification_mentions INTEGER NOT NULL,
      distinct_companies INTEGER NOT NULL,distinct_product_categories INTEGER NOT NULL,
      flavor_claim_mentions INTEGER NOT NULL,
      product_name_mentions INTEGER NOT NULL,
      source_snapshot_date TEXT NOT NULL,point_in_time_validated INTEGER NOT NULL DEFAULT 0,
      zero_interpretation TEXT NOT NULL DEFAULT 'NO_MATCHED_CAA_NOTIFICATION_IN_SNAPSHOT',
      PRIMARY KEY(flavor_id,month_start));
    CREATE TABLE flavor_weekly_activity_v2(
      flavor_id TEXT NOT NULL REFERENCES flavor_concepts_v2(flavor_id),
      country_iso2 TEXT NOT NULL CHECK(country_iso2='JP'),geo_basis TEXT NOT NULL,
      week_start TEXT NOT NULL,notification_mentions INTEGER NOT NULL,
      distinct_companies INTEGER NOT NULL,
      flavor_claim_mentions INTEGER NOT NULL,
      source_snapshot_date TEXT NOT NULL,point_in_time_validated INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY(flavor_id,week_start));
    CREATE TABLE flavor_module_features_v2(
      flavor_id TEXT PRIMARY KEY REFERENCES flavor_concepts_v2(flavor_id),
      country_iso2 TEXT NOT NULL CHECK(country_iso2='JP'),as_of_date TEXT NOT NULL,
      caa_notification_mentions INTEGER NOT NULL,mext_reference_mentions INTEGER NOT NULL,
      distinct_companies INTEGER NOT NULL,distinct_product_categories INTEGER NOT NULL,
      associated_flavor_count INTEGER NOT NULL,first_caa_notification TEXT,last_caa_notification TEXT,
      notifications_last_12w INTEGER NOT NULL,notifications_prior_12w INTEGER NOT NULL,
      labels_validated INTEGER NOT NULL DEFAULT 0,point_in_time_validated INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE flavor_global_crosswalk_review_v2(
      flavor_id TEXT NOT NULL REFERENCES flavor_concepts_v2(flavor_id),
      provisional_global_id TEXT NOT NULL,
      suggestion_rule TEXT NOT NULL DEFAULT 'MATCHING_CANONICAL_SEED_KEY',
      approval_status TEXT NOT NULL DEFAULT 'REVIEW_REQUIRED',
      PRIMARY KEY(flavor_id,provisional_global_id));
    CREATE TABLE flavor_build_qa_v2(key TEXT PRIMARY KEY,value TEXT NOT NULL);
    CREATE INDEX idx_flavor_mention_source_v2 ON flavor_mentions_v2(source,source_record_id);
    CREATE INDEX idx_flavor_mention_concept_v2 ON flavor_mentions_v2(flavor_id,evidence_date);
    CREATE INDEX idx_flavor_links_concept_v2 ON flavor_product_links_v2(flavor_id,evidence_date);
    CREATE INDEX idx_flavor_links_source_v2 ON flavor_product_links_v2(source,source_record_id);
    CREATE INDEX idx_flavor_assoc_concept_v2 ON flavor_associations_v2(flavor_id_a,flavor_id_b);
    CREATE VIEW m1_flavor_evidence_v2 AS
      SELECT l.flavor_id,f.canonical_name,f.concept_type,l.source,l.source_record_id,
        l.country_iso2,l.geo_basis,l.evidence_date,l.date_type,l.product_name_ja,
        l.product_category_ja,l.company_name_ja,l.product_form_class,
        l.best_relation_type,l.mention_fields,l.matched_aliases,l.approval_status,l.source_url
      FROM flavor_product_links_v2 l JOIN flavor_concepts_v2 f USING(flavor_id);
    CREATE VIEW m2_flavor_features_unlabeled_v2 AS SELECT * FROM flavor_module_features_v2;
    CREATE VIEW m3_flavor_monthly_v2 AS SELECT * FROM flavor_monthly_activity_v2;
    CREATE VIEW m3_flavor_weekly_v2 AS SELECT * FROM flavor_weekly_activity_v2;
    CREATE VIEW m4_flavor_japan_presence_v2 AS
      SELECT f.flavor_id,f.canonical_name,'JP' AS country_iso2,
      'regulatory_jurisdiction OR national_food_reference (source-specific)' AS geo_basis,
      x.caa_notification_mentions,x.mext_reference_mentions,x.distinct_companies,
      x.first_caa_notification,x.last_caa_notification,'DOCUMENTARY_PRESENCE_NOT_PROVEN_SALES' AS interpretation
      FROM flavor_module_features_v2 x JOIN flavor_concepts_v2 f USING(flavor_id);
    CREATE VIEW m5_flavor_rag_links_v2 AS
      SELECT l.flavor_id,f.canonical_name,l.source,l.source_record_id,
      d.document_id,d.document_text,d.original_language,d.source_url,
      l.evidence_date,l.best_relation_type,l.approval_status
      FROM flavor_product_links_v2 l
      JOIN flavor_concepts_v2 f USING(flavor_id)
      JOIN m5_evidence_documents d ON d.source=l.source AND d.source_record_id=l.source_record_id;
    ''')

class Trie:
    def __init__(self):self.root={}
    def add(self,key,value):
        t=self.root
        for ch in key:t=t.setdefault(ch,{})
        t.setdefault('_values',[]).append(value)
    def find(self,s):
        found=[]
        for i,ch in enumerate(s):
            node=self.root.get(ch);j=i
            while node is not None:
                if '_values' in node:
                    for value in node['_values']:
                        # Latin letters must match entire words.
                        if ((i>0 and s[i-1].isascii() and s[i-1].isalpha() and ch.isascii() and ch.isalpha()) or
                            (j+1<len(s) and s[j+1].isascii() and s[j+1].isalpha() and s[j].isascii() and s[j].isalpha())):continue
                        found.append((i,j+1,value))
                j+=1
                node=node.get(s[j]) if j<len(s) else None
        # suppress substring aliases when a longer match covers them, except if
        # distinct concepts (e.g. Dubai chocolate + chocolate)
        best={}
        for i,j,(fid,alias) in found:
            old=best.get((fid,i))
            if old is None or j-i>old[1]-old[0]:best[(fid,i)]=(i,j,fid,alias)
        return list(best.values())

def relation(field,text,i,j):
    # Claim classification based on source wording, not assumed ingredient chemistry.
    suffix=text[j:j+10];prefix=text[max(0,i-4):i]
    if field=='functional_component_ja':return 'FUNCTIONAL_COMPONENT_TEXT','CONTEXTUAL'
    if field=='functional_ingredient_source_ja':return 'FUNCTIONAL_INGREDIENT_SOURCE_TEXT','CONTEXTUAL'
    if re.match(r'(?:の)?(?:味|風味|テイスト|フレーバー|香り)',suffix):return 'FLAVOR_CLAIM_TEXT','FLAVOR_CUE'
    if re.match(r'(?:の)?(?:入り|入|含有|配合|使用)',suffix):return 'INGREDIENT_OR_INCLUSION_CLAIM_TEXT','INCLUSION_CUE'
    if re.search(r'(味|風味|フレーバー)$',prefix):return 'FLAVOR_CLAIM_TEXT','FLAVOR_CUE'
    if field=='product_name_ja':return 'PRODUCT_NAME_MENTION','PRODUCT_NAME'
    return 'FOOD_DESCRIPTION_MENTION','DESCRIPTION'

RANK={'FLAVOR_CLAIM_TEXT':0,'INGREDIENT_OR_INCLUSION_CLAIM_TEXT':1,'PRODUCT_NAME_MENTION':2,
      'FOOD_DESCRIPTION_MENTION':3,'FUNCTIONAL_INGREDIENT_SOURCE_TEXT':4,
      'FUNCTIONAL_COMPONENT_TEXT':5,'MEXT_FOOD_REFERENCE':6}

def csv_export(conn, table, path):
    cur=conn.execute('SELECT * FROM '+table);heads=[x[0] for x in cur.description]
    with path.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(heads)
        for batch in iter(lambda:cur.fetchmany(5000),[]):w.writerows(batch)

def build(db_in, outdir):
    db_in=db_in.resolve();outdir=outdir.resolve()
    if not db_in.is_file():raise FileNotFoundError(db_in)
    if outdir.exists():raise RuntimeError('Refus écrasement: '+str(outdir))
    outdir.mkdir(parents=True)
    target=outdir/'sillage_japan_flavor_evidence_v2.sqlite'
    src=sqlite3.connect(f'file:{db_in.as_posix()}?mode=ro',uri=True)
    dst=sqlite3.connect(target)
    src.backup(dst);src.close();dst.execute('PRAGMA foreign_keys=ON');dst.execute('PRAGMA journal_mode=DELETE')
    if dst.execute("select count(*) from sqlite_master where type='table' and name='flavor_concepts_v2'").fetchone()[0]:
        raise RuntimeError('Already V2, input must be V1')
    set_up(dst)
    catalog={};alias_map=defaultdict(set);meta={}; alias_conflicts=[]
    for name,ctyp,aliases in SEEDS:
        fid='FLV_'+name
        catalog[fid]=(name,ctyp,'CURATED_FLAVOR_VOCABULARY')
        for alias in aliases.split('|'):
            if valid_alias(alias):alias_map[norm(alias)].add((fid,alias,'SEED_ALIAS'))
    # Include ALL MEXT families as food-reference concepts (even if not currently
    # seen in CAA), but match only specific searchable food names against CAA.
    fams=dst.execute("select distinct food_family_ja from mext_foods where food_family_ja is not null").fetchall()
    mextfamily_to_fid={};ignored=[]
    for (family,) in fams:
        key=norm(family)
        if not key:continue
        existing=sorted({fid for (fid,_,_) in alias_map.get(key,set()) if fid.startswith('FLV_')})
        if existing:fid=existing[0]
        else:
            fid='JP_MEXT_FOOD_'+make_hash(key)
            catalog[fid]=(family,'MEXT_FOOD_FAMILY','SOURCE_MEXT_FAMILY_HEURISTIC')
        mextfamily_to_fid[key]=fid
        if valid_alias(family) and key not in {norm(x) for x in GENERIC_MEXT}:
            alias_map[key].add((fid,family,'MEXT_FAMILY_LABEL'))
        else:ignored.append(family)
    # Remove problematic duplicate aliases mapping to distinct flavors. Preserve
    # the alias vocabulary record with a pending status; matching chooses seeds
    # preferentially and marks ambiguous results for review.
    ambiguity={k for k,v in alias_map.items() if len({x[0] for x in v})>1}
    for fid,(lab,ctyp,origin) in sorted(catalog.items()):
        dst.execute('INSERT INTO flavor_concepts_v2 VALUES (?,?,?,?,0,?)',(fid,lab,ctyp,origin,'AUTO_CANDIDATE'))
    alias_rows=[];trie=Trie(); seen_fid_alias=set()
    for key,vals in alias_map.items():
        for fid,alias,origin in sorted(vals):
            if (fid,key) not in seen_fid_alias:
                alias_rows.append((fid,alias,key,origin));seen_fid_alias.add((fid,key))
            trie.add(key,(fid,alias))
    dst.executemany('INSERT INTO flavor_aliases_v2 VALUES (?,?,?,?)',alias_rows)
    for (pid,) in dst.execute('SELECT target_provisional_id FROM pilot_japan_presence_summary'):
        fid='FLV_'+pid.removeprefix('TMP_')
        if fid in catalog:
            dst.execute('INSERT INTO flavor_global_crosswalk_review_v2(flavor_id,provisional_global_id) VALUES (?,?)',(fid,pid))
    print('CATALOGUE:',len(catalog),'concepts candidats |',len(alias_rows),'alias | ambigus',len(ambiguity),flush=True)

    mention_insert='''INSERT OR IGNORE INTO flavor_mentions_v2
      (mention_id,flavor_id,source,source_record_id,source_field,matched_alias,match_start,context_text,
       relation_type,quality_tier,country_iso2,geo_basis,evidence_date,date_type,
       product_name_ja,company_name_ja,product_form_class,source_url)
      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)'''
    link_insert='''INSERT INTO flavor_product_links_v2
      (flavor_id,source,source_record_id,country_iso2,geo_basis,evidence_date,date_type,
       product_name_ja,company_name_ja,product_form_class,product_category_ja,
       best_relation_type,mention_fields,matched_aliases,source_url)
       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)'''
    a_insert='''INSERT INTO flavor_associations_v2
       (source,source_record_id,flavor_id_a,flavor_id_b,country_iso2,geo_basis,
        evidence_date,product_name_ja,company_name_ja) VALUES(?,?,?,?,?,?,?,?,?)'''
    mention_buffer=[];link_buffer=[];association_buffer=[];discover_buffer=[]
    stats=Counter();caaconcept=defaultdict(set);mextconcept=defaultdict(set)
    discovery_cue=re.compile(r'([\u3040-\u30ffa-zA-Z\u3400-\u9fffー]{2,18})(味|風味|フレーバー|テイスト|入り|香り)')
    for r in dst.execute('''SELECT notification_id, product_name_ja,food_description_ja,
        functional_ingredient_source_ja,functional_component_ja,
        notification_date,company_name_ja,product_form_class,
        legal_food_category_ja,source_url FROM caa_filings'''):
        nid,name,desc,ingr,comp,dt,company,form,cat,url=r
        texts=dict(zip(FIELDS_CAA,[name,desc,ingr,comp]));rec_links=defaultdict(list)
        for field,value in texts.items():
            if not value:continue
            t=norm(value)
            for i,j,fid,alias in trie.find(t):
                # Guard against Japanese partial-word collisions: e.g. short
                # MEXT family ジン must not match ジンジャー; パイ not パイナップル.
                # Short MEXT family names are retained as references, but not
                # used for substring CAA extraction: ジン in ヘスペリジン or パイ
                # in パイナップル creates massive false positives.
                if catalog[fid][2]=='SOURCE_MEXT_FAMILY_HEURISTIC' and len(norm(alias))<=2:
                    continue
                if fid=='FLV_GRAPE' and t[j:].startswith('フルーツ'):
                    continue
                if fid=='FLV_ROSE' and t[j:].startswith('ヒップ'):
                    continue
                # Avoid redundant overlapping aliases of same concept/field.
                rel,tier=relation(field,t,i,j)
                if norm(alias) in ambiguity: tier='AMBIGUOUS_ALIAS_REVIEW'
                mid=make_hash('CAA|'+str(nid)+'|'+fid+'|'+field+'|'+str(i)+'|'+alias)
                mention_buffer.append((mid,fid,'CAA',nid,field,alias,i,t[max(0,i-15):min(len(t),j+15)],
                    rel,tier,'JP','regulatory_jurisdiction',dt,'notification_date',name,company,form,url))
                rec_links[fid].append((rel,field,alias,i,j))
            # New candidate terms: never auto-promote arbitrary brand fragments to flavors.
            if field in ('product_name_ja','food_description_ja'):
                for m in discovery_cue.finditer(t):
                    phrase=m.group(1)
                    if len(phrase)<2 or phrase in {'加工食品','商品','うれしい','美味しい','おいしい'}:continue
                    did=make_hash('DISC|'+str(nid)+'|'+field+'|'+str(m.start())+'|'+phrase)
                    discover_buffer.append((did,nid,field,name,m.group(2),phrase,t[max(0,m.start()-20):m.end()+20],
                        'JP',dt))
        for fid,matches in rec_links.items():
            best=min((x[0] for x in matches),key=lambda s:RANK.get(s,99))
            fields='|'.join(sorted({x[1] for x in matches}))
            aliases='|'.join(sorted({x[2] for x in matches}))
            link_buffer.append((fid,'CAA',nid,'JP','regulatory_jurisdiction',dt,'notification_date',name,
                company,form,cat,best,fields,aliases,url))
            caaconcept[fid].add(nid)
        fids=sorted(rec_links)
        # Only count distinct concept pairs in each declaration; no automatic
        # pair for Dubai chocolate -> pistachio unless both terms are found.
        # Two nested labels are not two paired flavours. For instance,
        # グレープフルーツ contains グレープ, and 黒ごま contains ごま.
        hierarchical={frozenset(('FLV_BLACK_SESAME','FLV_SESAME')),
                      frozenset(('FLV_GRAPEFRUIT','FLV_GRAPE'))}
        for ix,fa in enumerate(fids):
            for fb in fids[ix+1:]:
                if frozenset((fa,fb)) in hierarchical:continue
                if not any(field_a!=field_b or end_a<=start_b or end_b<=start_a
                       for _,field_a,_,start_a,end_a in rec_links[fa]
                       for _,field_b,_,start_b,end_b in rec_links[fb]):
                    continue
                association_buffer.append(('CAA',nid,fa,fb,'JP','regulatory_jurisdiction',dt,name,company))
        stats['caa_total']+=1
        if fids:stats['caa_with_at_least_one_flavor']=stats['caa_with_at_least_one_flavor']+1
    print('CAA analysées:',stats['caa_total'],'avec saveur/aliment',stats['caa_with_at_least_one_flavor'],flush=True)
    dst.executemany(mention_insert,mention_buffer)
    dst.executemany(link_insert,link_buffer)
    dst.executemany(a_insert,association_buffer)
    dst.executemany('''INSERT OR IGNORE INTO flavor_discovery_review_v2
       (discovery_id,source_record_id,source_field,product_name_ja,cue,phrase_before_cue,context_text,country_iso2,evidence_date)
        VALUES (?,?,?,?,?,?,?,?,?)''',discover_buffer)
    dst.commit();del mention_buffer,link_buffer,association_buffer,discover_buffer

    m_mentions=[];m_links=[]
    for fc, family, name,cat,grp,url in dst.execute('''SELECT food_code,food_family_ja,food_name_ja,
          food_group_name_ja,food_group_code,source_url FROM mext_foods'''):
        key=norm(family);fid=mextfamily_to_fid.get(key)
        if fid:
            m_links.append((fid,'MEXT',fc,'JP','national_food_reference',None,'source_snapshot',name,
                None,None,cat,'MEXT_FOOD_REFERENCE','food_family_ja',family,url))
            mextconcept[fid].add(fc)
            mid=make_hash('MEXT|'+fc+'|'+fid+'|family')
            m_mentions.append((mid,fid,'MEXT',fc,'food_family_ja',family,0,family,
                'MEXT_FOOD_REFERENCE','FOOD_REFERENCE','JP','national_food_reference',None,'source_snapshot',name,None,None,url))
        # other explicit aliases within MEXT food names can enrich food-flavor
        # evidence (e.g. 味噌 + いわし or 抹茶入り). Maintain same food_code.
        mtext=norm(name)
        for i,j,mfid,alias in trie.find(mtext):
            if mfid==fid:continue
            rel,tier=relation('food_description_ja',mtext,i,j)
            mid=make_hash('MEXT|'+fc+'|'+mfid+'|'+str(i)+'|'+alias)
            m_mentions.append((mid,mfid,'MEXT',fc,'food_name_ja',alias,i,mtext[max(0,i-15):j+15],
                'MEXT_NAME_MENTION','FOOD_REFERENCE_TEXT','JP','national_food_reference',None,'source_snapshot',name,None,None,url))
            m_links.append((mfid,'MEXT',fc,'JP','national_food_reference',None,'source_snapshot',name,
                None,None,cat,'MEXT_NAME_MENTION','food_name_ja',alias,url))
            mextconcept[mfid].add(fc)
    dst.executemany(mention_insert,m_mentions)
    dst.executemany('INSERT OR IGNORE INTO flavor_product_links_v2 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', [
        (*x,'LEXICAL_CANDIDATE') for x in m_links])
    dst.commit()
    print('MENTIONS:',dst.execute('select count(*) from flavor_mentions_v2').fetchone()[0],
          'LINKS:',dst.execute('select count(*) from flavor_product_links_v2').fetchone()[0],
          'ASSOCIATIONS:',dst.execute('select count(*) from flavor_associations_v2').fetchone()[0],flush=True)

    # Monthly/weekly time series only represent dated declarations; MEXT has no
    # per-food observation dates and is NOT counted as a dated event.
    active=dst.execute("SELECT DISTINCT flavor_id FROM flavor_product_links_v2 WHERE source='CAA'").fetchall()
    first='2015-04-01'; last='2026-11-01' # end of CAA Nov 2026 snapshot
    periods=[];m=first
    while m<=last:periods.append(m);m=month_add(m)
    weekly=list(weeks_between('2015-04-01',DATE_SNAPSHOT))
    month_agg=defaultdict(lambda: {'nids':set(),'companies':set(),'categories':set(),'flavor_nids':set(),'name_nids':set()})
    week_agg=defaultdict(lambda: {'nids':set(),'companies':set(),'flavor_nids':set()})
    recs=dst.execute('''SELECT flavor_id,source_record_id,evidence_date,company_name_ja,
          product_category_ja,best_relation_type
          FROM flavor_product_links_v2 WHERE source='CAA' AND evidence_date IS NOT NULL''').fetchall()
    for fid,nid,dt,company,category,rel in recs:
        mm=iso_month(dt);d=date.fromisoformat(dt);ww=(d-timedelta(days=d.weekday())).isoformat()
        ma=month_agg[fid,mm];wa=week_agg[fid,ww]
        ma['nids'].add(nid);wa['nids'].add(nid)
        if company:ma['companies'].add(company);wa['companies'].add(company)
        if category:ma['categories'].add(category)
        if rel=='FLAVOR_CLAIM_TEXT':ma['flavor_nids'].add(nid);wa['flavor_nids'].add(nid)
        if rel=='PRODUCT_NAME_MENTION':ma['name_nids'].add(nid)
    monthly_rows=[];weekly_rows=[]
    for (fid,) in active:
        for m in periods:
            a=month_agg.get((fid,m),{})
            monthly_rows.append((fid,'JP','regulatory_jurisdiction',m,
                len(a.get('nids',())),len(a.get('companies',())),len(a.get('categories',())),
                len(a.get('flavor_nids',())),len(a.get('name_nids',())),DATE_SNAPSHOT))
        # 4+ observations and at least 12 calendar weeks span to avoid a huge
        # empty weekly panel; series are still exploratory (as-of not verified).
        observed=[dt for ff,nid,dt,*_ in recs if ff==fid]
        if len(observed)>=4 and (date.fromisoformat(max(observed))-date.fromisoformat(min(observed))).days>=84:
            for w in weekly:
                a=week_agg.get((fid,w),{})
                weekly_rows.append((fid,'JP','regulatory_jurisdiction',w,
                    len(a.get('nids',())),len(a.get('companies',())),len(a.get('flavor_nids',())),DATE_SNAPSHOT))
    dst.executemany('''INSERT INTO flavor_monthly_activity_v2
        (flavor_id,country_iso2,geo_basis,month_start,notification_mentions,distinct_companies,
         distinct_product_categories,flavor_claim_mentions,product_name_mentions,source_snapshot_date)
         VALUES (?,?,?,?,?,?,?,?,?,?)''',monthly_rows)
    dst.executemany('''INSERT INTO flavor_weekly_activity_v2
        (flavor_id,country_iso2,geo_basis,week_start,notification_mentions,distinct_companies,
         flavor_claim_mentions,source_snapshot_date) VALUES (?,?,?,?,?,?,?,?)''',weekly_rows)
    cutoff_12=(date.fromisoformat(DATE_SNAPSHOT)-timedelta(days=84)).isoformat()
    cutoff_24=(date.fromisoformat(DATE_SNAPSHOT)-timedelta(days=168)).isoformat()
    a_stats={}
    for fid,nid,dt,company,category,rel in recs:
        v=a_stats.setdefault(fid,{'ids':set(),'companies':set(),'categories':set(),'first':dt,'last':dt,'recent':set(),'prior':set()})
        v['ids'].add(nid)
        if company:v['companies'].add(company)
        if category:v['categories'].add(category)
        v['first']=min(v['first'],dt);v['last']=max(v['last'],dt)
        if dt>=cutoff_12:v['recent'].add(nid)
        elif dt>=cutoff_24:v['prior'].add(nid)
    pairpartners=defaultdict(set)
    for fa,fb in dst.execute('SELECT DISTINCT flavor_id_a,flavor_id_b FROM flavor_associations_v2'):
        pairpartners[fa].add(fb);pairpartners[fb].add(fa)
    fea=[]
    for fid in catalog:
        x=a_stats.get(fid,{});fea.append((fid,'JP',DATE_SNAPSHOT,len(x.get('ids',())),len(mextconcept.get(fid,())),
          len(x.get('companies',())),len(x.get('categories',())),len(pairpartners.get(fid,())),
          x.get('first'),x.get('last'),len(x.get('recent',())),len(x.get('prior',()))))
    dst.executemany('''INSERT INTO flavor_module_features_v2
       (flavor_id,country_iso2,as_of_date,caa_notification_mentions,mext_reference_mentions,
        distinct_companies,distinct_product_categories,associated_flavor_count,
        first_caa_notification,last_caa_notification,notifications_last_12w,notifications_prior_12w)
       VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',fea)
    dst.commit()
    print('SERIES:',len(monthly_rows),'mensuelles,',len(weekly_rows),'hebdomadaires',flush=True)

    tables=['flavor_concepts_v2','flavor_aliases_v2','flavor_mentions_v2','flavor_product_links_v2',
      'flavor_associations_v2','flavor_discovery_review_v2','flavor_monthly_activity_v2',
      'flavor_weekly_activity_v2','flavor_module_features_v2','flavor_global_crosswalk_review_v2']
    counts={t:dst.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in tables}
    from_caa=dst.execute('SELECT COUNT(*) FROM caa_filings').fetchone()[0]
    from_mext=dst.execute('SELECT COUNT(*) FROM mext_foods').fetchone()[0]
    integrity=dst.execute('PRAGMA integrity_check').fetchone()[0]
    fk=dst.execute('PRAGMA foreign_key_check').fetchall()
    if (from_caa,from_mext)!=(11680,2538) or integrity!='ok' or fk:raise RuntimeError((from_caa,from_mext,integrity,fk[:2]))
    # Each CAA filing must be preserved, even if no detected flavour in name;
    # for unmatched filings, V1 caa_filings remains accessible.
    caa_linked=dst.execute("SELECT COUNT(DISTINCT source_record_id) FROM flavor_product_links_v2 WHERE source='CAA'").fetchone()[0]
    monthly_sum=dst.execute('select sum(notification_mentions) from flavor_monthly_activity_v2').fetchone()[0] or 0
    caa_link_counts=dst.execute("SELECT COUNT(*) FROM flavor_product_links_v2 WHERE source='CAA'").fetchone()[0]
    if monthly_sum!=caa_link_counts:raise RuntimeError(('Monthly conservation mismatch',monthly_sum,caa_link_counts))
    qa={'version':'SILLAGE_JAPAN_FLAVOR_EVIDENCE_V2',
        'database_input_sha256':hashlib.sha256(db_in.read_bytes()).hexdigest(),
        'input':str(db_in),'snapshot_date':DATE_SNAPSHOT,'sqlite_integrity':integrity,
        'foreign_key_errors':len(fk),'original_caa_filings':from_caa,
        'original_mext_foods':from_mext,'caa_filings_with_detected_food_flavor':caa_linked,
        'caa_filings_without_flavor_match_retained_in_caa_filings':from_caa-caa_linked,
        'distinct_caa_flavor_record_links':caa_link_counts,
        'monthly_notification_mentions_sum':monthly_sum,
        'non_exclusive_concept_links':True,'MEXT_is_not_CAA_monthly_activity':True,
        'lexical_alias_ambiguities':len(ambiguity),'ignored_generic_mext_families':len(ignored),
        'tables':counts,
        'matcha_caa_declared':dst.execute("select count(*) from flavor_product_links_v2 where flavor_id='FLV_MATCHA' and source='CAA'").fetchone()[0],
        'pistachio_caa_declared':dst.execute("select count(*) from flavor_product_links_v2 where flavor_id='FLV_PISTACHIO' and source='CAA'").fetchone()[0],
        'dubai_chocolate_caa_declared':dst.execute("select count(*) from flavor_product_links_v2 where flavor_id='FLV_DUBAI_CHOCOLATE' and source='CAA'").fetchone()[0],
        'disclaimer':['Presence = explicit textual food/flavor evidence in a Japanese regulatory declaration, OR source food reference, NOT proof of physical ingredient, actual sales or consumption.',
          'M1-M5 data contracts are available, but buzz/trend labels, 12-week predictions and cross-market results are NOT fabricated.',
          'Lexical matches require semantic review (Japanese brand names, nested aliases, homonyms, Japanese NLP not complete).',
          'Flavor association = co-mentions in same CAA record, NOT proven pairing or recipe composition.',
          'Snapshot as-of 2026-11-30: historical point-in-time validity NOT independently established; hindsight leakage risk.',
          'All 11,680 original CAA and 2,538 original MEXT records remain in V1 tables; 0 detections means not matched by this dictionary, NOT no presence.',
          'Source rights and third-party training/reuse permissions require review.',
          'This creates a new V2 db; the V1 source and global SILLAGE master are untouched.']}
    for k,v in qa.items():dst.execute('INSERT INTO flavor_build_qa_v2 VALUES (?,?)',(k,json.dumps(v,ensure_ascii=False)))
    dst.commit()
    (outdir/'QA_FLAVORS_V2.json').write_text(json.dumps(qa,ensure_ascii=False,indent=2),encoding='utf-8')
    for tab in ['m1_flavor_evidence_v2','m2_flavor_features_unlabeled_v2','m3_flavor_monthly_v2',
            'm3_flavor_weekly_v2','m4_flavor_japan_presence_v2','flavor_associations_v2',
            'flavor_discovery_review_v2','flavor_concepts_v2','flavor_global_crosswalk_review_v2']:
        csv_export(dst,tab,outdir/(tab+'.csv'))
    # For M5 export source texts only for flavor-linked records with their evidence IDs.
    with (outdir/'m5_flavor_rag_evidence_v2.jsonl').open('x',encoding='utf-8') as f:
        for row in dst.execute('SELECT flavor_id,canonical_name,source,source_record_id,document_id,document_text,original_language,source_url,evidence_date,best_relation_type,approval_status FROM m5_flavor_rag_links_v2'):
            data=dict(zip(('flavor_id','canonical_name','source','source_record_id','document_id','document_text','original_language','source_url','evidence_date','relation_type','approval_status'),row))
            f.write(json.dumps(data,ensure_ascii=False)+'\n')
    examples=dst.execute("SELECT product_name_ja,matched_aliases,best_relation_type,source_record_id FROM flavor_product_links_v2 WHERE flavor_id='FLV_MATCHA' AND source='CAA' ORDER BY evidence_date LIMIT 5").fetchall()
    dst.close()
    print('=== SUCCESS SILLAGE JAPAN FLAVOR V2 ===',flush=True)
    print('Caa preserved',from_caa,'| MEXT preserved',from_mext,'| CAA filings with matches',caa_linked,flush=True)
    print('TABLE COUNTS:',counts,flush=True)
    print('MATCHA EXAMPLES:',examples,flush=True)
    print('DATABASE:',target,flush=True)
    return qa

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path,help='Existing Japan Evidence V1 sqlite (read only)')
    p.add_argument('--output',type=Path,help='Unique output directory (new only)')
    a=p.parse_args()
    candidates=[Path('SILLAGE_JAPAN_EVIDENCE_V1/sillage_japan_evidence_v1.sqlite'),
                Path('SILLAGE_JAPAN_EVIDENCE_V1.sqlite'),
                Path(__file__).resolve().parent/'sillage_japan_evidence_v1.sqlite',
                Path('/mnt/data/SILLAGE_JAPAN_EVIDENCE_V1.sqlite')]
    inp=a.input or next((p for p in candidates if p.exists()),None)
    if inp is None:raise SystemExit('Base V1 introuvable. Indiquer --input chemin_du_sqlite_V1')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    out=a.output or Path('SILLAGE_DATA_MASTER_V1/04_master')/('japan_flavor_v2_'+stamp)
    build(inp,out)
if __name__=='__main__':main()
