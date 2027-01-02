-- Run in the Supabase SQL Editor. It is safe to run again after a change.
-- Private bucket: 5 MB per file, audio and JSON only.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('recordings', 'recordings', false, 5242880,
        array['audio/webm', 'audio/mp4', 'audio/ogg', 'application/json'])
on conflict (id) do nothing;

-- Visitors may add files with the expected names. There is no rule for
-- reading, changing or deleting, so the page can do none of those.
drop policy if exists "recorder can add files" on storage.objects;
create policy "recorder can add files"
on storage.objects for insert to anon
with check (
  bucket_id = 'recordings'
  and name ~ '^s[a-z0-9]{10}/(profile\.json|done\.json|delete\.json|c[0-9]{2}_(fusha|dialect)_t[0-9]{1,2}\.(webm|m4a|ogg))$'
);

-- The recording page shows how many people took part. This returns two numbers
-- and nothing else: visitors still cannot list, read or change any recording.
create or replace function public.study_counts()
returns json
language sql stable security definer
set search_path = ''
as $$
  with files as (
    select split_part(name, '/', 1) as speaker, split_part(name, '/', 2) as file
    from storage.objects
    where bucket_id = 'recordings'
  ),
  -- everyone who saved at least one recording, finished or not; opening the page is not enough
  clips as (
    select distinct speaker, split_part(file, '_t', 1) as clip   -- a card recorded again counts once
    from files
    where file ~ '^c[0-9]{2}_'
      and speaker not in (select speaker from files where file = 'delete.json')
      and speaker not in ('stest000000', 's7keb6n63fd', 'sm2f8d6sh4v')   -- our own tests
  )
  select json_build_object('people', (select count(distinct speaker) from clips),
                           'clips', (select count(*) from clips));
$$;
revoke all on function public.study_counts() from public;
grant execute on function public.study_counts() to anon;

-- To stop collecting, run:
-- drop policy "recorder can add files" on storage.objects;
