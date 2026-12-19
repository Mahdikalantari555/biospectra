import { fromFile } from "geotiff";
(async()=>{ const t = await fromFile("/tmp/rt/demo.tif"); const im = await t.getImage(); const fd: any = im.fileDirectory;
console.log(Object.keys(fd).slice(0,10), typeof fd.loadValue, fd.GeoKeyDirectory, im.getGeoKeys());
if (fd.loadValue) console.log(await fd.loadValue("GeoKeyDirectory"));
console.log(Object.getOwnPropertyNames(Object.getPrototypeOf(fd)).slice(0,30));
})();
