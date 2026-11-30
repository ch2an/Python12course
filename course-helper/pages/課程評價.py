import streamlit as st


OPT_REVIEWS_URL = (
    "https://www.1111opt.com.tw/search-result/"
    "JTdCJTIydHlwZSUyMiUzQTAlMkMlMjJvcmRlciUyMiUzQSUyMi1tb2RpZnlfdGltZSUy"
    "MiUyQyUyMmNvbGxlZ2VfaWQlMjIlM0ExMDkzNTIzNiU3RA"
)


st.title("課程評價")
st.caption(
    "以下內容由 1111 OPT 網站提供。本頁只嵌入外部網站，不會下載或保存評價。"
)
st.info(
    "嵌入畫面可以瀏覽評價，但搜尋功能可能無法正常運作。"
    "要搜尋課程，或遇到下方空白時，請使用按鈕前往 1111 OPT 原網站。"
)
st.link_button("前往 1111 OPT 搜尋課程評價", OPT_REVIEWS_URL)

st.components.v1.iframe(
    OPT_REVIEWS_URL,
    height=800,
    scrolling=True,
)

st.caption(
    "開啟外部網站時，該網站可能會依自己的規則處理瀏覽資料；"
    "請以網站提供的內容和使用規範為準。"
)
