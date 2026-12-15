# 그때와 지금

지금 미국 시장과 닮았던 과거를 찾아, 그때와 지금의 지표를 나란히 보여주는 사이트예요.
평일마다 GitHub Actions가 FRED에서 자료를 받아 저절로 업데이트돼요.

## 파일

- `index.html`: 사이트 화면
- `data.js`: 자동으로 만들어지는 자료 (손대지 않아요)
- `assets/moments/`: "과거는 정답이 아니에요" 글자 장면
- `scripts/build_data.py`: FRED에서 받아 `data.js`를 만드는 스크립트
- `scripts/eras.json`: 사건 이름과 설명
- `scripts/schedule.json`: 물가 발표·금리 결정 일정 (2027년 12월까지. 해가 바뀌면 새로 넣어요)
- `.github/workflows/update-data.yml`: 평일 한국시간 밤 10시 17분 자동 실행

## 자료 (모두 무료)

- FRED: NASDAQ100, VIXCLS, DGS10, DGS2, T10Y2Y, DFEDTARU, DFEDTAR, CPIAUCSL, CPILFESL, PPIFIS, RSAFS, UNRATE
- 로버트 실러 자료(github.com/datasets/s-and-p-500): S&P 500 기업 이익 (채점용)

## 공유 링크

주소 끝에 `#2018-12`처럼 연-월을 붙이면 그달과 지금을 비교한 화면이 열려요.
