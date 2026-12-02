create table if not exists public.course_reviews (
    id uuid primary key default gen_random_uuid(),
    course_id text,
    offering_id text,
    course_name text not null,
    teacher text not null,
    semester text not null,
    review_date date,
    rating smallint check (rating between 1 and 5),
    review_text text not null,
    tags text[] not null default array[]::text[],
    source text not null check (
        source in ('student', 'legacy_opt_summary')
    ),
    status text not null default 'pending' check (
        status in ('pending', 'approved', 'rejected')
    ),
    attests_taken boolean not null default false,
    legacy_key text unique,
    created_at timestamptz not null default now(),
    moderated_at timestamptz,
    check (length(trim(review_text)) > 0),
    check (source <> 'student' or (rating is not null and attests_taken))
);

create index if not exists course_reviews_approved_course_idx
    on public.course_reviews (course_id, status);
create index if not exists course_reviews_pending_created_idx
    on public.course_reviews (status, created_at desc);
create index if not exists course_reviews_name_teacher_idx
    on public.course_reviews (course_name, teacher);

alter table public.course_reviews enable row level security;

revoke all on public.course_reviews from anon, authenticated;
grant select, insert, update on public.course_reviews to service_role;
