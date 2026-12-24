# Etiket Atölyesi: sözleşme

Tek kullanıcılı, localhost'ta çalışan etiketleme aracı. Backend FastAPI (`backend/app`), arayüz React (`frontend/src`), tek port 8790.

Katmanlar: `domain` (saf veri) <- `ports` (Protocol) <- `services` (kurallar) ; `adapters` portları uygular ; `api` yalnız HTTP. `container.py` parçaları bağlar. Servisler adaptör import etmez.

## Ses yazma kuralları
- Kaydetme önce SQLite'a (`data/atolye.db`) girer. `instant` kaynaklar (klasör, txt/csv/jsonl) aynı istekte dosyaya da yazılır. parquet ve tar `POST apply` ile yazılır.
- `write` hep ya da hiç. Mevcut metin `new` ise atla (yarım kalan işlem güvenle tekrarlanır), `expected` ise yaz, başka bir şeyse `SourceConflict`.
- Yazma: aynı klasörde geçici dosya -> fsync -> doğrula -> ilk yazmada orijinali `.etiket-yedek/` içine hardlink (olmazsa kopya) -> `os.replace` (WinError 5/32 için kısa yeniden deneme, sonra `FileBusy`).

## HTTP (hata gövdesi: `{"detail": "Türkçe mesaj"}`; 404, 409 çakışma, 422, 423 dosya kilitli)
```
GET    /api/fs?path=                      {path,parent,entries:[{name,path,dir}]}   path boşsa sürücüler ve kısayollar
POST   /api/audio/probe {path}            [Candidate]
GET    /api/audio/sources                 [{id,kind,path,label,text_field,instant,total,done,flagged,pending,error}]
POST   /api/audio/sources {kind,path,text_field,label}
DELETE /api/audio/sources/{id}            yalnız listeden çıkarır, dosyaya dokunmaz
GET    /api/audio/sources/{id}/records?offset&limit&status&q   {total,items:[{index,key,title,preview,duration,status,pending}]}
GET    /api/audio/sources/{id}/record?key=   {index,key,title,text,file_text,duration,words,status,pending}
PUT    /api/audio/sources/{id}/record?key=   {text?,expected?,status?}   status: open|done|flagged
GET    /api/audio/sources/{id}/audio?key=    ses (Range destekli)
GET    /api/audio/sources/{id}/peaks?key=    {duration,rate,peaks}
POST   /api/audio/sources/{id}/apply         {applied}
POST   /api/audio/sources/{id}/revert?key=   dosyaya işlenmemiş düzeltmeyi bırakır, kaydı döner
GET    /api/audio/sources/{id}/checks        görseldekiyle aynı biçim
POST   /api/audio/sources/{id}/reload        dosyayı yeniden okur

GET    /api/images/projects               [{id,path,label,total,done,boxes,error}]
POST   /api/images/projects {path,label}  klasör yoksa oluşturur
DELETE /api/images/projects/{id}          yalnız listeden çıkarır
GET    /api/images/projects/{id}/images   [{name,done,boxes}]        (boxes: sayı)
GET    /api/images/projects/{id}/groups   [{id,name,color,key,w,h}]   key: kutu koyan tuş; w,h: hazır kutu oranı ya da null
PUT    /api/images/projects/{id}/groups   [{id,name,color,key,w,h}]   kullanılan grup silinirse 409
GET    /api/images/projects/{id}/image?name=    {name,width,height,labels:{boxes:[{id,group_id,x,y,w,h}],done,revision}}
PUT    /api/images/projects/{id}/image?name=    {boxes,done,revision}   eski revision -> 409; yanıt yeni labels
GET    /api/images/projects/{id}/file?name=     görüntü dosyası
POST   /api/images/projects/{id}/upload         multipart files[] -> [{name}]
GET    /api/images/projects/{id}/videos          [{video,images,usable}]  dosya adına göre
POST   /api/images/projects/{id}/fill {end}      {start,images:[{name,revision}],objects,unmatched}  araları doldurur
GET    /api/images/projects/{id}/checks          [{id,title,hint,total,items:[{key,label,detail}]}]
POST   /api/images/projects/{id}/export {format:"yolo"|"coco",name,split:"none"|"video"|"mixed",share}   {folder,images,val,notes,extra_bytes}; isim varsa 409
GET    /api/images/projects/{id}/exports         [{name,format,folder,images,made}]

GET    /api/fs/drives                     [Google Drive klasörlerinin yolları]
POST   /api/transfer/pull {path,area:"ses"|"gorsel"}                  iş; Drive'dan veri/ altına
POST   /api/transfer/send {project_id,folder,destination,packed}      iş; folder: exports listesinden
GET    /api/transfer/{id}                 {id,kind,state:"running"|"done"|"failed"|"cancelled",done,total,path,kept,message}
POST   /api/transfer/{id}/cancel

GET    /api/live                          null | {project_id,mode,limit,phase,author,current,last,placed,labelled,empty,left,silent}
POST   /api/live {project_id,mode:"auto"|"step",limit?}      kullanıcı başlatır
POST   /api/live/next | /stop             kullanıcı: sıradaki, durdur
GET    /api/live/prompt                   ajana yapıştırılacak metin
POST   /api/live/claim {author,wait}      ajan: {state:"image",name,groups,...} | {state:"wait"} | {state:"finished"}
POST   /api/live/place {name,boxes:[{group,x,y,w,h}]}        ajan: yalnız sırası gelen görsele, yalnız oturum açıkken

GET    /api/suggestions?kind&target_id&key&status=open
POST   /api/suggestions {kind:"transcript"|"boxes",target_id,key,payload,author,note}
POST   /api/suggestions/{id}/accept | /reject
```
Kutular 0..1 normalize, sol üst köşe, EXIF uygulanmış (dik) görüntüye göre. Etiketler proje klasöründe `.etiket/` altında durur, böylece Drive/Colab'a klasörle birlikte taşınır.

## Tasarım kimliği
| Karar | Seçim |
|---|---|
| Konsept | Düzeltmen masası: karanlık odada tek metin, üstünde fosforlu kalem |
| Palet | zemin #000, yüzey #0f0f0e, çizgi #262522, metin #d8d4ca, ikincil #97928a, vurgu (kalem) #d8bd6a, tamam #8fb58a, sorun #d08770 |
| Yazı | Atkinson Hyperlegible Next (I, l, ı, 1 karışmaz); sayılar tabular |
| Şekil | 8px köşe, 1px çizgi, gölge ve degrade yok |
| Yoğunluk | sıkı araç; ana iş (metin ya da görsel) ekranın çoğunu alır |
| Hareket | yalnız durum değişimi 120-160 ms; klavye eylemlerinde animasyon yok |
