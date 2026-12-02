import streamlit as st

from course_review_store import load_course_reviews_from_supabase


@st.cache_data(ttl=60, show_spinner=False)
def cached_course_reviews(url, key, status):
    return load_course_reviews_from_supabase(url, key, status)
