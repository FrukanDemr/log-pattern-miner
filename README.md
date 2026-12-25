# log-pattern-miner

**Düzensiz log satırlarını okunabilir şablonlara indirgeyen ve seyrek/çeşitlenen örüntüler için basit bir sinyal üreten Python MVP’si.** Nginx erişim kayıtları, uygulama metin logları ve kernel metin kayıtlarıyla yerel olarak çalışır.

> Bu bir başlangıç prototipidir; Drain3 değildir, saldırı tespit sistemi değildir ve üretim hacmi için benchmark/garanti sunmaz. Aşağıdaki görseller mevcut kodun gerçekten yaptığı adımları gösterir.

## Bir satır projede nasıl ilerler?

Dosya veya `stdin` girdisi satır satır okunur. Yaygın değişken parçalar maskelenir, benzer token dizileri çevrimiçi bir şablonda gruplanır ve olay için puan hesaplanır. Tüm ham satırlar bellekte bir geçmiş olarak saklanmaz.

![Satırın girdiden JSONL olayına kadar izlediği akış](docs/diagrams/pipeline.png)

## Örnek: ham logdan maskelenmiş satıra

Aşağıdaki iki kayıt `examples/sample_mixed.log` içindeki sentetik örneklerden alınmıştır. IP’ler dokümantasyon için ayrılmış aralıklardandır; kimlikler uydurmadır.

![İki örnek satırda tarih, IP, sipariş numarası ve request ID maskelemesi](docs/diagrams/masking.png)

Programın tanıdığı örnekler: ISO ve Apache biçimli zaman damgaları; IPv4/IPv6; UUID; e-posta; `request_id`, `trace_id`, `user_id`, `pid` gibi yaygın alanlar; 12+ karakterli hex dizileri ve 6+ basamaklı sayılar. Üç basamaklı HTTP durum kodu gibi kısa sabit sayılar korunur.

Maskelenen alanlar benzer kayıtları aynı aday gruba yaklaştırır. Maskelenmeyen kelimeler ve değerler ise şablonda kalabilir.

## Benzer kayıtlar nasıl tek şablona dönüşür?

Miner önce token sayısı ve ilk tokenı aynı olan adayları arar. En iyi aday benzerlik eşiğini geçerse, değişen token konumlarını `<*>` yaparak şablonu geneller. Örnekte normalize edilmiş dokuz tokenın sekizi eşleşir: `8/9 ≈ 0.89`, varsayılan `0.50` eşiğini geçer. Böylece `response_ms=12` ile `response_ms=11` tek değişken slota dönüşür.

![Aday eşleşmesinden değişen tokenı genelleyen çevrimiçi şablon](docs/diagrams/clustering.png)

İkinci kayıt işlendikten sonra oluşan şablon:

```text
<TIMESTAMP> nginx access client=<IP> method=GET path=/api/orders/<NUM> status=200 request_id=<ID> <*>
```

`examples/sample_mixed.log` dosyası işlenirken bu ikinci kaydın JSONL olayı şöyledir:

```json
{
  "line_number": 2,
  "source": "examples/sample_mixed.log",
  "template_id": "T000001",
  "template": "<TIMESTAMP> nginx access client=<IP> method=GET path=/api/orders/<NUM> status=200 request_id=<ID> <*>",
  "count": 2,
  "frequency_score": 0.5,
  "entropy_score": 0.0,
  "anomaly_score": 0.4,
  "anomaly": false
}
```

## Anomali puanı ne anlama gelir?

Bu, anlaşılır ve ayarlanabilir bir **sezgisel sinyaldir**; eğitimli model veya güvenlik alarmı değildir. Frekans bileşeni aynı şablonun daha önce kaç kez görüldüğünü, entropi bileşeni ise yakın dönem şablon çeşitliliğini kullanır.

![Frekans ve normalize Shannon entropisinin birleşik puanı ve eşik kararı](docs/diagrams/scoring.png)

```text
frekans = 1 / (şablonun bu olaydan önceki sayısı + 1)
entropi = yakın dönem şablon kimliklerinin normalize Shannon entropisi (0–1)
puan = 0.80 × frekans + 0.20 × entropi
anomaly = puan >= --threshold     # varsayılan eşik: 0.80
```

Önceki sayısı `0` olan yeni şablon, homojen bir pencerede `1.0` frekans ve `0.0` entropi alır: puanı `0.80` olur ve varsayılan eşikte işaretlenir. Aynı şablonun ikinci örneğinde frekans `0.50`, entropi `0.0` ise puan `0.40` olur. Yeni örüntü tek başına saldırı veya arıza kanıtı değildir; eşik ve pencere boyutu gerçek iş yüküne göre ayarlanmalıdır.

## Kurulum ve çalıştırma

- Python 3.10+
- Çalışma zamanı bağımlılığı yok

Depo kökünde:

```bash
python -m pip install -e .
log-pattern-miner examples/sample_mixed.log --summary
```

Kurulum yapmadan:

```bash
PYTHONPATH=src python -m log_pattern_miner examples/sample_mixed.log --summary
```

Tek dosya, birden çok dosya veya canlı stdin akışı:

```bash
log-pattern-miner /var/log/nginx/access.log --format jsonl
tail -F /var/log/nginx/access.log | log-pattern-miner --format jsonl -
```

`-`, stdin anlamına gelir. Birden çok dosya aynı miner durumu içinde sırayla işlenir. Varsayılan çıktı JSONL’dir; `--format table` kısa tablo verir. `--summary` toplam satır/şablon/işaretli kayıt sayılarını stderr’e yazar.

| Seçenek | Ne yapar | Varsayılan |
|---|---|---:|
| `--similarity` | Şablon eşleştirme eşiği; 0–1 arası | `0.50` |
| `--threshold` | Anomali işaretleme eşiği; 0–1 arası | `0.80` |
| `--window-size` | Entropi hesabında kullanılan yakın dönem kayıt sayısı | `256` |
| `--format` | `jsonl` veya `table` çıktı biçimi | `jsonl` |
| `--summary` | İşlem bitince kısa özeti stderr’e yazar | Kapalı |

## Gizlilik: maskeleme tam redaksiyon değildir

`mask_dynamic()` yaygın değişken biçimleri tanır; tüm log üreticilerini veya tüm kişisel/gizli veri türlerini tanıdığı iddiası yoktur. JSONL satırına ham log metnini ayrı alan olarak eklemez, ancak tanımadığı sabit içerik maskelenmiş şablonda ve terminal çıktısında kalabilir. Kaynak dosya adı da `source` alanında görünebilir. Gerçek logları paylaşmadan önce kendi gizlilik/güvenlik denetiminden geçir; bu araç bir veri silme veya sır temizleme aracı değildir.

## MVP’de olanlar ve olmayanlar

**Var:** akışta tek satır işleme; yaygın zaman/IP/UUID/ID/uzun sayı maskeleme; token tabanlı çevrimiçi şablon eşleştirme ve basit genelleme; sınırlı son-kayıt penceresinde frekans/entropi puanı; JSONL/tablo çıktı; özet; standart kütüphane testleri.

**Henüz yok:** tam Drain/Drain3 ağacı veya uyumluluğu; çok satırlı stack trace birleştirme; journald ikili biçimi; diske kalıcı indeks; dağıtık işleme; çevrimiçi öğrenilen eşik; yapılandırılabilir maskeleme kuralları; benchmark, yüksek hacim garantisi veya üretime hazır alarm politikası. Aday araması token sayısı ve ilk tokenla sınırlandığı için farklı önekli ama benzer kayıtlar ayrı kalabilir. Bellek yaklaşık olarak eşsiz şablon sayısı ve sınırlı entropi penceresiyle artar.

## Testler

Dış test paketi gerektirmeyen testleri çalıştır:

```bash
python -m unittest discover -s tests -v
```

## Proje dosyaları

- `src/log_pattern_miner/normalizer.py`: yaygın dinamik parçaları maskeler.
- `src/log_pattern_miner/miner.py`: çevrimiçi şablonlar, sayaçlar ve puanlama.
- `src/log_pattern_miner/cli.py`: dosya/stdin CLI’si ve JSONL/tablo çıktısı.
- `tests/`: normalizer, miner ve CLI testleri.
- `examples/sample_mixed.log`: sentetik Nginx, uygulama ve kernel satırları.
- `docs/diagrams/*.mmd`: diyagramların düzenlenebilir kaynakları; yanlarındaki PNG’ler README’de gösterilir.

## Lisans

Bu başlangıç paketine lisans dosyası eklenmedi; kullanım ve yeniden dağıtım lisansı ayrıca seçilmelidir.
